"""Failover across Azure Communication Services resources.

Every ACS capability the platform uses — MeetingApp's identities, tokens and chat, Fate Reader's
transactional email — is backed by a *pool* of resources rather than a single connection string: a
primary and a backup. When the primary stops answering, the pool moves to the backup and the feature
keeps working; when the primary recovers, the pool moves back on its own.

Three properties are what make this worth a module rather than a ``try``/``except`` at each call
site.

**A failure is remembered, not rediscovered.** A dead resource that is retried on every request costs
every caller its latency before anything useful happens, and the App Service runs *one worker with 32
threads for the whole site* — so a resource that hangs rather than refusing would park threads that
every app shares. After a failure a resource is skipped for :data:`COOLDOWN_SECONDS`, so exactly one
request per minute pays the discovery cost. The cooldown then expires and the resource is tried
again, which is the entire fail-back mechanism: there is no health check to run and nothing to
reset by hand.

**An operation is retried whole, on one resource.** ``run()`` takes a callable that receives the
resource, so everything a logical unit needs happens on the *same* one. This is not tidiness — ACS
identities are resource-scoped, so resolving two participants' identities under two separate failover
decisions could put them on different resources, where they cannot see or call each other. Retrying
the whole unit makes that unrepresentable.

**Only service failures fail over.** :data:`FAILOVER_ERRORS` is Azure/OS/value errors — the things
that mean "this resource did not answer". A caller's own ``PermissionError`` or a validation
``ValueError`` must be raised *before* entering ``run()``, because retrying it on the backup would
turn one honest rejection into two pointless round trips and the same rejection.

The pool is empty when nothing is configured, and :meth:`Pool.available` is false — callers report
the capability as unavailable exactly as they did with a single connection string, so an
unconfigured deployment degrades the house way.
"""

from __future__ import annotations

import logging
import os
import threading
import time
from dataclasses import dataclass
from urllib.parse import urlsplit

from azure.core.exceptions import AzureError

_log = logging.getLogger(__name__)

# What counts as "this resource did not answer". ValueError is included because a malformed
# connection string is a property of the resource's configuration, and the backup deserves its turn.
FAILOVER_ERRORS = (AzureError, OSError, ValueError)

# How long a resource is skipped after it fails. Long enough that a dead resource is not re-probed by
# every request, short enough that recovery is picked up without a deploy.
COOLDOWN_SECONDS = 60.0


class NotConfigured(RuntimeError):
    """No resource in the pool is configured — the capability is unavailable, not broken."""


@dataclass(frozen=True)
class Resource:
    """One ACS resource: what to call, what to call it, and who it sends mail as."""

    name: str
    """Short stable id, taken from the endpoint host (``acsgo2``). Recorded in the database against
    every identity and thread minted here, because those ids are meaningless on any other resource."""

    role: str
    """``primary`` or ``backup`` — for logging and diagnostics only; order is the pool's."""

    connection: str
    """The full ``endpoint=...;accesskey=...`` connection string. Never leaves the server."""

    endpoint: str
    """``https://<host>`` — handed to the browser alongside a minted token so the client SDK talks to
    the same resource the token came from."""

    sender: str = ""
    """The verified ``From`` address. Email only, and resource-specific: a sender is verified against
    one resource's domain, so a connection string and a sender travel together or neither works."""


def parse_connection_string(conn: str) -> tuple[str, str]:
    """Return ``(endpoint, access_key)`` from a ``key=value;`` ACS connection string."""
    parts = dict(piece.split("=", 1) for piece in conn.split(";") if "=" in piece)
    endpoint = (parts.get("endpoint") or "").rstrip("/")
    access_key = parts.get("accesskey") or ""
    if not endpoint or not access_key:
        raise ValueError("ACS connection string missing endpoint or accesskey")
    return endpoint, access_key


def resource_name(endpoint: str) -> str:
    """``https://acsgo2.unitedstates.communication.azure.com`` -> ``acsgo2``.

    The first label of the host is the ACS resource name, which is stable, human-readable in a log
    line, and short enough to store beside every identity row.
    """
    host = urlsplit(endpoint).hostname or endpoint
    return host.split(".", 1)[0].lower()


def _build(role: str, conn: str, sender: str = "") -> Resource | None:
    conn = (conn or "").strip()
    if not conn:
        return None
    try:
        endpoint, _ = parse_connection_string(conn)
    except ValueError:
        _log.warning("acs: ignoring malformed %s connection string", role)
        return None
    return Resource(
        name=resource_name(endpoint),
        role=role,
        connection=conn,
        endpoint=endpoint,
        sender=(sender or "").strip(),
    )


def from_env(
    primary_env: str,
    backup_env: str,
    *,
    sender_env: str = "",
    backup_sender_env: str = "",
) -> list[Resource]:
    """Read a primary/backup pair out of the environment, dropping whatever is unset.

    An email pool additionally needs a sender per resource; a resource whose sender is missing is
    dropped, because ACS verifies a sender address against one resource's domain and the pair is
    only usable together.
    """
    out: list[Resource] = []
    wants_sender = bool(sender_env or backup_sender_env)
    for role, conn_env, snd_env in (
        ("primary", primary_env, sender_env),
        ("backup", backup_env, backup_sender_env),
    ):
        resource = _build(
            role, os.environ.get(conn_env, ""), os.environ.get(snd_env, "") if snd_env else ""
        )
        if resource is None:
            continue
        if wants_sender and not resource.sender:
            _log.warning(
                "acs: %s email resource %s has no sender address (%s) — skipping",
                role,
                resource.name,
                snd_env or "unset",
            )
            continue
        out.append(resource)
    return out


class Pool:
    """An ordered set of interchangeable ACS resources with per-resource failure memory.

    Built fresh from the environment on each construction, so a pool is cheap to create but is
    normally cached per module — the failure memory is the point, and a discarded pool forgets it.
    """

    def __init__(self, label: str, resources: list[Resource]):
        self.label = label
        self._resources = list(resources)
        self._lock = threading.Lock()
        self._blocked_until: dict[str, float] = {}

    # -- shape -----------------------------------------------------------------------------------

    def available(self) -> bool:
        """True when at least one resource is configured. Not a health check — nothing is called."""
        return bool(self._resources)

    def all_resources(self) -> list[Resource]:
        """Every configured resource, in declared order (primary first)."""
        return list(self._resources)

    def by_name(self, name: str) -> Resource | None:
        """Look a resource up by its short name — how a stored identity or thread finds its home."""
        for resource in self._resources:
            if resource.name == name:
                return resource
        return None

    def names(self) -> set[str]:
        """The names of every configured resource, for filtering stored rows."""
        return {resource.name for resource in self._resources}

    def preferred(self) -> Resource | None:
        """The resource ``run()`` would try first. Cheap, and makes no network call."""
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

    def _mark_failed(self, resource: Resource, exc: BaseException) -> None:
        with self._lock:
            self._blocked_until[resource.name] = time.monotonic() + COOLDOWN_SECONDS
        _log.warning(
            "acs %s: %s resource %s failed, skipping it for %.0fs: %s: %s",
            self.label,
            resource.role,
            resource.name,
            COOLDOWN_SECONDS,
            type(exc).__name__,
            str(exc)[:200],
        )

    def _mark_ok(self, resource: Resource) -> None:
        with self._lock:
            recovered = self._blocked_until.pop(resource.name, None) is not None
        if recovered:
            _log.info(
                "acs %s: %s resource %s is answering again", self.label, resource.role, resource.name
            )

    # -- running ---------------------------------------------------------------------------------

    def run(self, operation):
        """Run ``operation(resource)`` against the first resource that answers.

        Returns ``(value, resource)`` so the caller knows where the work landed — which matters,
        because anything ACS mints is only valid on the resource that minted it.

        Raises :class:`NotConfigured` when the pool is empty, and re-raises the last failure when
        every resource has been tried.
        """
        ordered = self._ordered()
        if not ordered:
            raise NotConfigured(f"{self.label} is not configured")

        last: BaseException | None = None
        for index, resource in enumerate(ordered):
            try:
                value = operation(resource)
            except FAILOVER_ERRORS as exc:
                self._mark_failed(resource, exc)
                last = exc
                continue
            self._mark_ok(resource)
            if index:
                _log.warning(
                    "acs %s: served by %s resource %s after %d failure(s)",
                    self.label,
                    resource.role,
                    resource.name,
                    index,
                )
            return value, resource

        assert last is not None
        raise last

    def run_on(self, resource: Resource, operation):
        """Run against one specific resource, with no failover, still recording its health.

        This is for work that is *pinned*: a chat thread exists on the resource that created it and
        nowhere else, so retrying it elsewhere would turn a plain outage into a confusing 404.
        """
        try:
            value = operation(resource)
        except FAILOVER_ERRORS as exc:
            self._mark_failed(resource, exc)
            raise
        self._mark_ok(resource)
        return value


def status(pool: Pool) -> list[dict]:
    """A small JSON-safe view of a pool, for diagnostics endpoints."""
    now = time.monotonic()
    with pool._lock:  # noqa: SLF001 - the pool's own reporting helper
        blocked = dict(pool._blocked_until)  # noqa: SLF001
    out = []
    for resource in pool.all_resources():
        until = blocked.get(resource.name, 0.0)
        out.append(
            {
                "name": resource.name,
                "role": resource.role,
                "endpoint": resource.endpoint,
                "healthy": until <= now,
                "cooldownSeconds": max(0, round(until - now)) if until > now else 0,
            }
        )
    return out
