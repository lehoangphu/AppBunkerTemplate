"""Failover across Azure AI Speech resources.

Every Speech capability the platform has — the Translator demos' browser recognition, Fate Reader's
dictation, MasterBuilder's "Talk to edit", BookReader's narration and LegalRally's turn-by-turn
voice — used to read one ``AZURE_SPEECH_KEY``/``AZURE_SPEECH_REGION`` pair directly. One resource,
six apps, no second chance: when that resource stopped answering, every one of them lost its voice
at the same moment and each reported it as its own local failure.

That is not hypothetical. ``PhuAzureSpeech`` sits in the ``MSFT Employee 150 with limit``
subscription, which is disabled and read-only, so ``issueToken`` there answers **401** — measured,
not assumed. Recognition and narration were down across the site with nothing saying so.

This module is the same shape as :mod:`acs_pool`, for the same reasons, and the reasoning there
applies here almost word for word:

**A failure is remembered, not rediscovered.** A dead resource retried on every request costs every
caller its latency first, and the App Service runs *one worker with 32 threads for the whole site*.
After a failure a resource is skipped for :data:`COOLDOWN_SECONDS`; the cooldown expiring *is* the
fail-back mechanism, so there is no health check to run and nothing to reset by hand.

**An authentication failure is durable and is treated differently.** A denied key, or a subscription
that has been disabled, answers exactly the same way in sixty seconds — so 401/403 gets
:data:`AUTH_COOLDOWN_SECONDS` (15 minutes) and is reported as ``needsAttention``. Without that
distinction a resource nobody can fix keeps charging users a round trip a minute, while reading as
merely "unhealthy" in between, which is how a *configured* backup gets mistaken for a *working* one.

**Only service failures fail over.** :func:`_should_failover` is the whole of it: a timeout, a
network error, 401/403, 408, 429 and any 5xx mean "this resource did not answer" and the next one
deserves its turn. **A 400 does not.** Speech answers 400 to an unknown voice name or invalid SSML,
which is the caller's fault and will be the caller's fault on every resource — retrying it elsewhere
turns one honest rejection into two round trips and the same rejection, and would break LegalRally's
deliberate "retry once with a known-good voice" path by consuming the 400 it keys off.

**A token is scoped to the region that minted it.** :func:`mint_token` therefore returns
``(token, region)`` together and every browser client uses the region from that reply rather than
the one in its bootstrap config, so a failover to a resource in another region is invisible to the
page. Keep it that way: a token from one region presented to another is a 401 in the SDK, with no
error a user could act on.

The pool is empty when nothing is configured and :func:`is_enabled` is false — callers report the
capability as unavailable exactly as they did with a single key, so an unconfigured deployment
degrades the house way.
"""

from __future__ import annotations

import logging
import os
import threading
import time
import urllib.error
import urllib.request
from dataclasses import dataclass

_log = logging.getLogger(__name__)

# How long a resource is skipped after it fails. Long enough that a dead resource is not re-probed by
# every request, short enough that recovery is picked up without a deploy.
COOLDOWN_SECONDS = 60.0

# The same, for a failure that needs a human — a rotated key, a disabled subscription.
AUTH_COOLDOWN_SECONDS = 900.0

# Minting a token is a tiny POST; anything slower than this is a resource that is not answering.
TOKEN_TIMEOUT_SECONDS = 10

# Synthesis is a real workload — a narration block can be a few hundred words.
SYNTHESIS_TIMEOUT_SECONDS = 60

# Statuses that mean "this resource did not answer", as opposed to "you asked for something wrong".
# 408/429 are the resource declining to serve *now*, which the other resource may well serve.
_FAILOVER_STATUSES = frozenset({401, 403, 408, 429})

# Statuses that mean the credentials are refused and waiting will not help.
_AUTH_STATUSES = frozenset({401, 403})

_KEY_VARS = ("AZURE_SPEECH_KEY", "SPEECH_KEY")
_REGION_VARS = ("AZURE_SPEECH_REGION", "SPEECH_REGION")
_NAME_VARS = ("AZURE_SPEECH_NAME",)

_BACKUP_KEY_VARS = ("AZURE_SPEECH_BACKUP_KEY",)
_BACKUP_REGION_VARS = ("AZURE_SPEECH_BACKUP_REGION",)
_BACKUP_NAME_VARS = ("AZURE_SPEECH_BACKUP_NAME",)

_ENV_VARS = (
    _KEY_VARS + _REGION_VARS + _NAME_VARS
    + _BACKUP_KEY_VARS + _BACKUP_REGION_VARS + _BACKUP_NAME_VARS
)


class SpeechError(RuntimeError):
    """Raised when a Speech resource is unreachable or refuses the request.

    ``status`` is the HTTP status Speech answered with, or ``None`` when the request never got an
    answer at all (timeout, DNS, connection refused). The difference decides both whether the pool
    fails over and whether a caller's own retry is worth anything — see :func:`_should_failover`
    and ``legalrally.voice.say``.
    """

    def __init__(self, message: str, status: int | None = None) -> None:
        super().__init__(message)
        self.status = status


class NotConfigured(SpeechError):
    """No Speech resource is configured — the capability is unavailable, not broken.

    A subclass of :class:`SpeechError` on purpose: every caller already handles that one, and an
    unconfigured deployment must degrade rather than 500.
    """


@dataclass(frozen=True)
class Resource:
    """One Azure AI Speech resource: what to call it, and what to call *with*."""

    name: str
    """Short stable id for logs and diagnostics. Taken from ``AZURE_SPEECH[_BACKUP]_NAME`` when set,
    otherwise the region — disambiguated by role when both resources share one region, which is
    exactly the case here (both are ``centralus``)."""

    role: str
    """``primary`` or ``backup`` — for logging and diagnostics only; the order is the pool's."""

    key: str
    """The subscription key. Never leaves the server: browsers get a ten-minute token instead."""

    region: str
    """The Azure region. Every Speech host is derived from it, and a minted token is only valid
    against it."""

    @property
    def token_url(self) -> str:
        return f"https://{self.region}.api.cognitive.microsoft.com/sts/v1.0/issueToken"

    @property
    def tts_url(self) -> str:
        """The synthesis host.

        Deliberately *not* ``AZURE_SPEECH_ENDPOINT``: that variable points at the Cognitive Services
        control plane (``https://<region>.api.cognitive.microsoft.com/``), which does not serve
        synthesis and answers 404.
        """
        return f"https://{self.region}.tts.speech.microsoft.com/cognitiveservices/v1"


def _first_env(names: tuple[str, ...]) -> str:
    for name in names:
        value = os.environ.get(name, "").strip()
        if value:
            return value
    return ""


def _build(
    role: str,
    key_vars: tuple[str, ...],
    region_vars: tuple[str, ...],
    name_vars: tuple[str, ...],
) -> Resource | None:
    key = _first_env(key_vars)
    region = _first_env(region_vars)
    if not key or not region:
        # Both halves or neither. A key without a region has no host to talk to and a region without
        # a key has nothing to authenticate with, so a half-configured resource is no resource —
        # reporting it as one would answer "yes, there is a backup" when there is not.
        if key or region:
            _log.warning(
                "speech: %s resource is half-configured (key=%s region=%s) — skipping",
                role,
                "set" if key else "unset",
                region or "unset",
            )
        return None
    return Resource(name=_first_env(name_vars) or region, role=role, key=key, region=region)


def from_env() -> list[Resource]:
    """Read the primary/backup pair out of the environment, dropping whatever is unset."""
    out: list[Resource] = []
    for role, key_vars, region_vars, name_vars in (
        ("primary", _KEY_VARS, _REGION_VARS, _NAME_VARS),
        ("backup", _BACKUP_KEY_VARS, _BACKUP_REGION_VARS, _BACKUP_NAME_VARS),
    ):
        resource = _build(role, key_vars, region_vars, name_vars)
        if resource is not None:
            out.append(resource)

    # Names are how a log line and a /config payload tell the two apart, so a collision is a real
    # loss of information rather than a cosmetic one — and it is the default case here, because both
    # resources live in centralus.
    seen: set[str] = set()
    deduped: list[Resource] = []
    for resource in out:
        name = resource.name
        if name in seen:
            name = f"{resource.name}-{resource.role}"
        seen.add(name)
        deduped.append(resource if name == resource.name else Resource(
            name=name, role=resource.role, key=resource.key, region=resource.region
        ))
    return deduped


def _is_auth(exc: BaseException) -> bool:
    return getattr(exc, "status", None) in _AUTH_STATUSES


def _should_failover(exc: BaseException) -> bool:
    """Whether trying the next resource could plausibly help.

    ``status is None`` means the request never got an answer — a timeout, a refused connection, DNS.
    That is the clearest possible "this resource did not answer", so the next one gets its turn.
    """
    status = getattr(exc, "status", None)
    if status is None:
        return True
    if status in _FAILOVER_STATUSES:
        return True
    return status >= 500


class Pool:
    """An ordered set of interchangeable Speech resources with per-resource failure memory."""

    def __init__(self, label: str, resources: list[Resource]):
        self.label = label
        self._resources = list(resources)
        self._lock = threading.Lock()
        self._blocked_until: dict[str, float] = {}
        self._last_error: dict[str, str] = {}
        self._needs_attention: set[str] = set()

    # -- shape -----------------------------------------------------------------------------------

    def available(self) -> bool:
        """True when at least one resource is configured. Not a health check — nothing is called."""
        return bool(self._resources)

    def all_resources(self) -> list[Resource]:
        return list(self._resources)

    def has_backup(self) -> bool:
        """Whether a second resource could actually serve right now.

        Counts resources that are not in cooldown, not connection strings: answering "yes, there is
        a backup" while it is denied is the reassurance someone accepts instead of going and fixing
        it.
        """
        return len(self.usable()) > 1

    def preferred(self) -> Resource | None:
        """The resource :meth:`run` would try first. Cheap, and makes no network call."""
        ordered = self._ordered()
        return ordered[0] if ordered else None

    # -- health ----------------------------------------------------------------------------------

    def _ordered(self) -> list[Resource]:
        """Healthy resources in declared order, then cooling-down ones in declared order.

        Cooling-down resources are appended rather than dropped: if every resource has failed
        recently the call must still be attempted, because "all of them are in cooldown" and "there
        is nothing to try" are very different things and only one of them is true.
        """
        now = time.monotonic()
        with self._lock:
            healthy = [r for r in self._resources if self._blocked_until.get(r.name, 0.0) <= now]
            cooling = [r for r in self._resources if self._blocked_until.get(r.name, 0.0) > now]
        return healthy + cooling

    def usable(self) -> list[Resource]:
        """Resources not currently known to be broken. Optimistic: never-tried counts as usable."""
        now = time.monotonic()
        with self._lock:
            return [r for r in self._resources if self._blocked_until.get(r.name, 0.0) <= now]

    def _mark_failed(self, resource: Resource, exc: BaseException) -> None:
        needs_attention = _is_auth(exc)
        cooldown = AUTH_COOLDOWN_SECONDS if needs_attention else COOLDOWN_SECONDS
        with self._lock:
            self._blocked_until[resource.name] = time.monotonic() + cooldown
            self._last_error[resource.name] = (
                f"{type(exc).__name__}: {str(exc).splitlines()[0][:120]}"
            )
            if needs_attention:
                self._needs_attention.add(resource.name)
            else:
                self._needs_attention.discard(resource.name)
        _log.warning(
            "speech %s: %s resource %s failed, skipping it for %.0fs%s: %s: %s",
            self.label,
            resource.role,
            resource.name,
            cooldown,
            " (needs attention — this will not fix itself)" if needs_attention else "",
            type(exc).__name__,
            str(exc)[:200],
        )

    def _mark_ok(self, resource: Resource) -> None:
        with self._lock:
            recovered = self._blocked_until.pop(resource.name, None) is not None
            self._last_error.pop(resource.name, None)
            self._needs_attention.discard(resource.name)
        if recovered:
            _log.info(
                "speech %s: %s resource %s is answering again",
                self.label,
                resource.role,
                resource.name,
            )

    # -- running ---------------------------------------------------------------------------------

    def run(self, operation):
        """Run ``operation(resource)`` against the first resource that answers.

        Returns ``(value, resource)`` so the caller knows where the work landed — which matters,
        because a token is only valid in the region that minted it.

        Raises :class:`NotConfigured` when the pool is empty, re-raises a caller error (a 400)
        immediately without trying anywhere else, and re-raises the last service failure when every
        resource has been tried.
        """
        ordered = self._ordered()
        if not ordered:
            raise NotConfigured("Speech is not configured on the server.")

        last: BaseException | None = None
        for index, resource in enumerate(ordered):
            try:
                value = operation(resource)
            except SpeechError as exc:
                if not _should_failover(exc):
                    # The caller asked for something this resource refused on its merits — an unknown
                    # voice, invalid SSML. Every other resource will refuse it identically, and
                    # LegalRally keys its own one-shot retry off exactly this status.
                    raise
                self._mark_failed(resource, exc)
                last = exc
                continue
            self._mark_ok(resource)
            if index:
                _log.warning(
                    "speech %s: served by %s resource %s after %d failure(s)",
                    self.label,
                    resource.role,
                    resource.name,
                    index,
                )
            return value, resource

        assert last is not None
        raise last


def status(pool: "Pool | None" = None) -> list[dict]:
    """A small JSON-safe view of the pool, for an app's ``…/config`` endpoint.

    ``healthy`` is network-free — it means "not in cooldown" — so a resource that has never been
    called reads as healthy even when its subscription is disabled. It becomes true only once the
    pool has learned something from real traffic.
    """
    pool = pool or get_pool()
    now = time.monotonic()
    with pool._lock:  # noqa: SLF001 - the pool's own reporting helper
        blocked = dict(pool._blocked_until)  # noqa: SLF001
        errors = dict(pool._last_error)  # noqa: SLF001
        attention = set(pool._needs_attention)  # noqa: SLF001
    out = []
    for resource in pool.all_resources():
        until = blocked.get(resource.name, 0.0)
        out.append(
            {
                "name": resource.name,
                "role": resource.role,
                "region": resource.region,
                "healthy": until <= now,
                "cooldownSeconds": max(0, round(until - now)) if until > now else 0,
                "lastError": errors.get(resource.name),
                "needsAttention": resource.name in attention,
            }
        )
    return out


# --- the process-wide pool ------------------------------------------------------------------------
#
# Cached, because the failure memory is the entire point and a pool rebuilt per request forgets it.
# Rebuilt only when the environment it was read from actually changes, so a test that swaps keys
# does not silently keep talking to the old ones.

_pool_lock = threading.Lock()
_pool: Pool | None = None
_pool_fingerprint: tuple[str, ...] | None = None


def _fingerprint() -> tuple[str, ...]:
    return tuple(os.environ.get(name, "") for name in _ENV_VARS)


def get_pool() -> Pool:
    global _pool, _pool_fingerprint
    fingerprint = _fingerprint()
    with _pool_lock:
        if _pool is None or _pool_fingerprint != fingerprint:
            _pool = Pool("speech", from_env())
            _pool_fingerprint = fingerprint
        return _pool


def reset() -> None:
    """Drop the cached pool, including its failure memory. Tests only."""
    global _pool, _pool_fingerprint
    with _pool_lock:
        _pool = None
        _pool_fingerprint = None


# --- what the apps actually call ------------------------------------------------------------------


def resources() -> list[Resource]:
    return get_pool().all_resources()


def is_enabled() -> bool:
    """True when *any* Speech resource is configured.

    Note what this deliberately does not do: it does not ask whether that resource is answering.
    A capability that hid itself the moment its primary went unhealthy would take the feature away
    from users the backup can serve perfectly well.
    """
    return get_pool().available()


def has_backup() -> bool:
    return get_pool().has_backup()


def region() -> str | None:
    """The region of the resource the next call would use — non-secret bootstrap for a page.

    Clients must still take the region from :func:`mint_token`'s reply, which is authoritative for
    the token they were handed. This is only for a config payload rendered before any token exists.
    """
    resource = get_pool().preferred()
    return resource.region if resource else None


def subscription_key() -> str | None:
    """The key of the resource the next call would use. Server-side only; never send it anywhere."""
    resource = get_pool().preferred()
    return resource.key if resource else None


def _post(
    resource: Resource,
    url: str,
    data: bytes,
    headers: dict[str, str],
    timeout: int,
) -> bytes:
    request = urllib.request.Request(url, data=data, method="POST", headers=headers)
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            return response.read()
    except urllib.error.HTTPError as exc:
        detail = ""
        try:
            detail = exc.read().decode("utf-8", errors="replace")[:200].strip()
        except OSError:
            pass
        raise SpeechError(
            f"Speech resource {resource.name} returned HTTP {exc.code}. {detail}".strip(),
            status=exc.code,
        ) from exc
    except (urllib.error.URLError, OSError, TimeoutError) as exc:
        raise SpeechError(
            f"Could not reach Speech resource {resource.name}: {exc}", status=None
        ) from exc


def mint_token() -> tuple[str, str]:
    """Exchange a subscription key for a token valid for roughly ten minutes.

    Returns ``(token, region)``. The region belongs to the resource that actually minted the token,
    so a caller that passes both to the browser is failover-safe with no further work.
    """

    def issue(resource: Resource) -> str:
        raw = _post(
            resource,
            resource.token_url,
            b"",
            {"Ocp-Apim-Subscription-Key": resource.key, "Content-Length": "0"},
            TOKEN_TIMEOUT_SECONDS,
        )
        token = raw.decode("utf-8").strip()
        if not token:
            # An empty 200 is a resource that is not really serving. Treat it as a service failure
            # so the backup is tried, rather than handing the browser a token it cannot use.
            raise SpeechError(
                f"Speech resource {resource.name} returned an empty token.", status=502
            )
        return token

    token, resource = get_pool().run(issue)
    return token, resource.region


def synthesize(
    ssml: str,
    output_format: str,
    *,
    user_agent: str = "prototype",
    timeout: int = SYNTHESIS_TIMEOUT_SECONDS,
) -> tuple[bytes, Resource]:
    """Synthesize SSML to audio bytes on whichever resource answers.

    Returns ``(audio, resource)``. A 400 — an unknown voice, malformed SSML — is raised straight
    through without touching the backup, because it is the caller's error everywhere.
    """

    def speak(resource: Resource) -> bytes:
        audio = _post(
            resource,
            resource.tts_url,
            ssml.encode("utf-8"),
            {
                "Ocp-Apim-Subscription-Key": resource.key,
                "Content-Type": "application/ssml+xml",
                "X-Microsoft-OutputFormat": output_format,
                "User-Agent": user_agent,
            },
            timeout,
        )
        if not audio:
            raise SpeechError(
                f"Speech resource {resource.name} returned no audio.", status=502
            )
        return audio

    return get_pool().run(speak)
