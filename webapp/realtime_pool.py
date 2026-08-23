"""Failover across Azure OpenAI **realtime** resources.

Every app that speaks to a realtime model — the two translators, BookReader's discussion mode and
VoiceAssistant — reaches it through a *pool* of resources rather than one endpoint and one key: a
primary and a backup. When the primary stops answering, the pool moves to the backup and the feature
keeps working; when the primary recovers, the pool moves back on its own.

This is the same shape as :mod:`acs_pool`, for the same reason — a dead resource retried on every
request costs every caller its latency first, and the App Service runs *one worker with 32 threads
for the whole site*. A failure is therefore remembered for :data:`COOLDOWN_SECONDS` and the resource
is skipped until then; the cooldown expiring **is** the fail-back mechanism, so there is no health
check to run and nothing to reset by hand.

**What makes realtime different from ACS: a resource only offers the deployments it actually has.**
The two realtime models are separate deployments — ``gpt-realtime-2.1`` (conversational) and
``gpt-realtime-translate`` (its own path and its own protocol) — and a backup resource is not
obliged to carry both. The backup in use today carries only the conversational one. That single fact
drives the whole interface:

* the unit of work is an **(resource, deployment) pair**, not a resource, because "can this request
  be served here" depends on both;
* :func:`Pool.attempts` takes the *kind* of work (``translate=True`` for the translation path) and
  only ever yields pairs that can actually serve it. A resource without the translation deployment
  is silently absent from that list rather than tried and refused — the alternative costs every
  live meeting a full connect timeout, per session, to rediscover a permanent fact;
* a resource that has *no* usable deployment at all is not in the pool.

Nothing here opens a socket. Callers do that themselves — some are ``async`` (``websockets``) and
some are sync (``websockets.sync.client``), and both simply loop over :func:`Pool.attempts` and
report the outcome with :meth:`Pool.note_ok` / :meth:`Pool.note_failed`.
"""

from __future__ import annotations

import logging
import os
import threading
import time
from dataclasses import dataclass, field
from urllib.parse import urlsplit

_log = logging.getLogger(__name__)

# How long a resource is skipped after it fails. Long enough that a dead resource is not re-probed
# by every request, short enough that recovery is picked up without a deploy.
COOLDOWN_SECONDS = 60.0

# gpt-realtime-translate answers on a path of its own. The ordinary realtime path rejects it
# outright, and this path rejects the conversational model — they are not interchangeable.
TRANSLATE_PATH = "/openai/v1/realtime/translations"
REALTIME_PATH = "/openai/v1/realtime"


@dataclass(frozen=True)
class Resource:
    """One Azure OpenAI resource, and **which realtime deployments it actually carries**."""

    name: str
    """Short stable id from the endpoint host (``phucredituscentral-resource``), for logging."""

    role: str
    """``primary`` or ``backup`` — for logging and diagnostics; ordering is the pool's."""

    endpoint: str
    """``https://<host>`` with no trailing slash. Never sent to a browser."""

    key: str
    """The subscription key. Server-side only — the browser never receives it."""

    deployments: tuple[str, ...] = ()
    """Conversational realtime deployments on *this* resource, preferred first."""

    translate_deployment: str = ""
    """The translation deployment on *this* resource, or ``""`` if it does not carry one."""

    @property
    def host(self) -> str:
        return self.endpoint.split("://", 1)[-1].rstrip("/")

    def serves(self, *, translate: bool) -> bool:
        """Whether this resource can serve that kind of request at all."""
        if not (self.endpoint and self.key):
            return False
        return bool(self.translate_deployment) if translate else bool(self.deployments)


@dataclass(frozen=True)
class Attempt:
    """One (resource, deployment) pair to try — everything a call site needs to open the socket."""

    resource: Resource
    deployment: str
    translate: bool = False

    @property
    def url(self) -> str:
        path = TRANSLATE_PATH if self.translate else REALTIME_PATH
        return f"wss://{self.resource.host}{path}?model={self.deployment}"

    @property
    def headers(self) -> dict:
        return {"api-key": self.resource.key}

    @property
    def key(self) -> tuple[str, str, bool]:
        """Identity of this pairing, for remembering which one last worked."""
        return (self.resource.name, self.deployment, self.translate)


def resource_name(endpoint: str) -> str:
    """``https://phu150uscentral-resource.services.ai.azure.com`` -> ``phu150uscentral-resource``."""
    host = urlsplit(endpoint).hostname or endpoint
    return host.split(".", 1)[0].lower()


def _env(name: str) -> str:
    return os.environ.get(name, "").strip()


def _first(names: tuple[str, ...]) -> str:
    for name in names:
        value = _env(name)
        if value:
            return value
    return ""


def _build(
    role: str,
    endpoint_vars: tuple[str, ...],
    key_vars: tuple[str, ...],
    deployment_vars: tuple[str, ...],
    translate_vars: tuple[str, ...],
) -> Resource | None:
    endpoint = _first(endpoint_vars).rstrip("/")
    key = _first(key_vars)
    if not (endpoint and key):
        return None

    deployments: list[str] = []
    for name in deployment_vars:
        value = _env(name)
        if value and value not in deployments:
            deployments.append(value)

    resource = Resource(
        name=resource_name(endpoint),
        role=role,
        endpoint=endpoint,
        key=key,
        deployments=tuple(deployments),
        translate_deployment=_first(translate_vars),
    )
    if not (resource.deployments or resource.translate_deployment):
        # Configured endpoint and key but nothing to call — not a usable resource.
        return None
    return resource


def from_env(
    *,
    endpoint_vars: tuple[str, ...],
    key_vars: tuple[str, ...],
    deployment_vars: tuple[str, ...],
    translate_vars: tuple[str, ...] = (),
    backup_endpoint_vars: tuple[str, ...] = (),
    backup_key_vars: tuple[str, ...] = (),
    backup_deployment_vars: tuple[str, ...] = (),
    backup_translate_vars: tuple[str, ...] = (),
) -> list[Resource]:
    """Read a primary/backup pair out of the environment, dropping whatever is unset.

    Each half is independent: a backup with no translation deployment configured simply does not
    offer the translation path, which is exactly the situation in production today.
    """
    out: list[Resource] = []
    primary = _build("primary", endpoint_vars, key_vars, deployment_vars, translate_vars)
    if primary:
        out.append(primary)
    backup = _build(
        "backup",
        backup_endpoint_vars,
        backup_key_vars,
        backup_deployment_vars,
        backup_translate_vars,
    )
    if backup:
        if primary and backup.name == primary.name:
            # Pointing the backup at the primary would silently reduce it to a second name for the
            # same single point of failure — a pool of one wearing two hats.
            _log.warning(
                "realtime: backup resource %s is the same as the primary — ignoring it",
                backup.name,
            )
        else:
            out.append(backup)
    return out


class Pool:
    """An ordered set of realtime resources with per-(resource, deployment) failure memory."""

    def __init__(self, label: str, resources: list[Resource]):
        self.label = label
        self._resources = list(resources)
        self._lock = threading.Lock()
        self._blocked_until: dict[tuple[str, str, bool], float] = {}
        self._preferred: dict[bool, tuple[str, str, bool]] = {}

    # -- shape -----------------------------------------------------------------------------------

    def available(self, *, translate: bool = False) -> bool:
        """True when some resource can serve that kind of request. Makes no network call."""
        return any(r.serves(translate=translate) for r in self._resources)

    def enabled(self) -> bool:
        """True when the feature can work at all, by either path."""
        return self.available() or self.available(translate=True)

    def all_resources(self) -> list[Resource]:
        return list(self._resources)

    def preferred_resource(self) -> Resource | None:
        """The resource a plain request would try first, ignoring health. For display only."""
        for resource in self._resources:
            if resource.serves(translate=False) or resource.serves(translate=True):
                return resource
        return None

    def deployment_names(self, *, translate: bool = False) -> list[str]:
        """Every distinct deployment name that could serve this kind of request."""
        out: list[str] = []
        for attempt in self.attempts(translate=translate):
            if attempt.deployment not in out:
                out.append(attempt.deployment)
        return out

    # -- ordering --------------------------------------------------------------------------------

    def attempts(self, *, translate: bool = False) -> list[Attempt]:
        """Every (resource, deployment) pair able to serve this request, best first.

        Ordering, in priority order:

        1. the pairing that last succeeded for this kind of request, if it is not cooling off;
        2. remaining healthy pairings in declared order (primary's deployments, then backup's);
        3. cooling-off pairings, last.

        Cooling pairings are appended rather than dropped, because "everything has failed recently"
        and "there is nothing to try" are very different states and only one of them is hopeless.
        """
        candidates: list[Attempt] = []
        for resource in self._resources:
            if not resource.serves(translate=translate):
                continue
            if translate:
                candidates.append(Attempt(resource, resource.translate_deployment, True))
            else:
                for deployment in resource.deployments:
                    candidates.append(Attempt(resource, deployment, False))

        now = time.monotonic()
        with self._lock:
            blocked = dict(self._blocked_until)
            preferred = self._preferred.get(translate)

        healthy = [a for a in candidates if blocked.get(a.key, 0.0) <= now]
        cooling = [a for a in candidates if blocked.get(a.key, 0.0) > now]

        if preferred:
            healthy.sort(key=lambda a: 0 if a.key == preferred else 1)
        return healthy + cooling

    # -- health ----------------------------------------------------------------------------------

    def note_failed(self, attempt: Attempt, exc: BaseException) -> None:
        """Record that this pairing did not answer, and skip it for the cooldown."""
        with self._lock:
            self._blocked_until[attempt.key] = time.monotonic() + COOLDOWN_SECONDS
            if self._preferred.get(attempt.translate) == attempt.key:
                self._preferred.pop(attempt.translate, None)
        _log.warning(
            "realtime %s: %s resource %s (%s) failed, skipping it for %.0fs: %s: %s",
            self.label,
            attempt.resource.role,
            attempt.resource.name,
            attempt.deployment,
            COOLDOWN_SECONDS,
            type(exc).__name__,
            str(exc)[:200],
        )

    def note_ok(self, attempt: Attempt) -> None:
        """Record that this pairing answered, and prefer it next time."""
        with self._lock:
            recovered = self._blocked_until.pop(attempt.key, None) is not None
            self._preferred[attempt.translate] = attempt.key
        if recovered:
            _log.info(
                "realtime %s: %s resource %s (%s) is answering again",
                self.label,
                attempt.resource.role,
                attempt.resource.name,
                attempt.deployment,
            )
        if attempt.resource.role != "primary":
            _log.warning(
                "realtime %s: served by %s resource %s (%s)",
                self.label,
                attempt.resource.role,
                attempt.resource.name,
                attempt.deployment,
            )

    def active(self, *, translate: bool = False) -> str:
        """The deployment name that last answered for this kind of request, or ``""``."""
        with self._lock:
            preferred = self._preferred.get(translate)
        return preferred[1] if preferred else ""

    def active_resource(self, *, translate: bool = False) -> str:
        """The resource name that last answered for this kind of request, or ``""``."""
        with self._lock:
            preferred = self._preferred.get(translate)
        return preferred[0] if preferred else ""


def status(pool: Pool) -> list[dict]:
    """A small JSON-safe view of a pool, for an app's ``…/config`` endpoint.

    Reports what each resource *carries* as well as whether it is answering, because "the backup
    cannot do translation" is a configuration fact worth seeing rather than inferring from a
    meeting that quietly runs on the fallback model.
    """
    now = time.monotonic()
    with pool._lock:  # noqa: SLF001 - the pool's own reporting helper
        blocked = dict(pool._blocked_until)  # noqa: SLF001

    out = []
    for resource in pool.all_resources():
        keys = [(resource.name, d, False) for d in resource.deployments]
        if resource.translate_deployment:
            keys.append((resource.name, resource.translate_deployment, True))
        until = max((blocked.get(k, 0.0) for k in keys), default=0.0)
        any_healthy = any(blocked.get(k, 0.0) <= now for k in keys)
        out.append(
            {
                "name": resource.name,
                "role": resource.role,
                "healthy": any_healthy,
                "cooldownSeconds": max(0, round(until - now)) if until > now and not any_healthy else 0,
                "deployments": list(resource.deployments),
                "translate": resource.translate_deployment or "",
            }
        )
    return out
