"""Verify Speech failover: the pool moves to the backup, and refuses to move for a caller's own error.

Every Speech capability on the platform — the two translator demos' browser recognition, Fate
Reader's dictation, MasterBuilder's "Talk to edit", BookReader's narration, LegalRally's turn-by-turn
voice — used to read one ``AZURE_SPEECH_KEY`` directly. ``primary-speech`` sits in a subscription
that has been disabled, so ``issueToken`` there answers **401** and all six were silently down.

This drives the real :mod:`speech_pool` and asserts the four things that actually matter:

1. a service failure on the primary is served by the backup, and the caller cannot tell;
2. a **400** (unknown voice, invalid SSML) is *not* failed over — it is the caller's error on every
   resource, and LegalRally keys its own one-shot retry off exactly that status;
3. a 401/403 gets the long "needs attention" cooldown rather than costing a round trip a minute;
4. every resource being in cooldown still results in a call being attempted, because "all of them
   have failed recently" and "there is nothing to try" are different things.

Then, if the environment is configured, it does the live thing: mints a token and synthesizes a
short line, and prints which resource actually served each.

    python webapp\\tools\\check_speech_failover.py
"""

from __future__ import annotations

import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import speech_pool  # noqa: E402

FAILURES: list[str] = []


def load_repo_env() -> None:
    """Read the repo-root ``.env`` the way ``app.py`` does, so this runs standalone.

    Deliberately a five-line parser rather than a dependency: this tool has to be runnable before
    anything is installed, and the only thing it needs is ``AZURE_SPEECH*``.
    """
    env_file = Path(__file__).resolve().parents[2] / ".env"
    if not env_file.exists():
        return
    for line in env_file.read_text(encoding="utf-8", errors="replace").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        name, value = line.split("=", 1)
        os.environ.setdefault(name.strip(), value.strip())


def check(label: str, ok: bool, extra: str = "") -> None:
    if not ok:
        FAILURES.append(label)
    print(("PASS " if ok else "FAIL ") + label + (f" -> {extra}" if extra else ""))


def _pool() -> speech_pool.Pool:
    return speech_pool.Pool(
        "test",
        [
            speech_pool.Resource(name="main", role="primary", key="k1", region="centralus"),
            speech_pool.Resource(name="spare", role="backup", key="k2", region="westus"),
        ],
    )


def _failing(status: int | None, only: str = "main"):
    def op(resource: speech_pool.Resource) -> str:
        if resource.name == only:
            raise speech_pool.SpeechError(f"boom {status}", status=status)
        return resource.name

    return op


def always_500(resource: speech_pool.Resource):
    raise speech_pool.SpeechError("down", status=500)


def unit() -> None:
    print("== pool behaviour ==")

    for status in (401, 403, 408, 429, 500, 503, None):
        pool = _pool()
        value, resource = pool.run(_failing(status))
        check(
            f"status {status} on the primary is served by the backup",
            value == "spare" and resource.name == "spare",
            f"served by {resource.name}",
        )

    # A 400 is the caller's error and is refused identically everywhere. Failing over would cost a
    # second round trip for the same answer, and would consume the status LegalRally retries on.
    pool = _pool()
    try:
        pool.run(_failing(400))
    except speech_pool.SpeechError as exc:
        check("status 400 is raised without trying the backup", exc.status == 400, str(exc))
    else:
        check("status 400 is raised without trying the backup", False, "no error raised")
    check(
        "a 400 does not put the primary in cooldown",
        len(pool.usable()) == 2,
        f"usable={[r.name for r in pool.usable()]}",
    )

    # Auth failures wait for a human, so they are remembered for much longer and flagged.
    pool = _pool()
    pool.run(_failing(401))
    entry = {row["name"]: row for row in speech_pool.status(pool)}["main"]
    check("401 marks the primary needsAttention", entry["needsAttention"] is True, str(entry))
    check(
        "401 uses the long cooldown",
        entry["cooldownSeconds"] > speech_pool.COOLDOWN_SECONDS,
        f"{entry['cooldownSeconds']}s",
    )
    check("401 records why", bool(entry["lastError"]), str(entry["lastError"]))
    check("the pool reports one usable resource left", pool.has_backup() is False)

    pool = _pool()
    pool.run(_failing(503))
    entry = {row["name"]: row for row in speech_pool.status(pool)}["main"]
    check(
        "503 uses the ordinary cooldown",
        0 < entry["cooldownSeconds"] <= speech_pool.COOLDOWN_SECONDS,
        f"{entry['cooldownSeconds']}s",
    )
    check("503 is not flagged as needing attention", entry["needsAttention"] is False)

    # Fail-back: the cooldown expiring is the whole mechanism, so a success must clear it. Tested on
    # a single-resource pool, because with a backup present a later call is served by the *backup*
    # and the primary is never touched — which is correct, and is why this needs its own fixture.
    solo = speech_pool.Pool(
        "test", [speech_pool.Resource(name="main", role="primary", key="k", region="centralus")]
    )
    try:
        solo.run(_failing(503))
    except speech_pool.SpeechError:
        pass
    check("a lone failing resource is put in cooldown", len(solo.usable()) == 0)
    value, _ = solo.run(lambda resource: resource.name)
    entry = {row["name"]: row for row in speech_pool.status(solo)}["main"]
    check(
        "a later success clears the cooldown",
        value == "main" and entry["healthy"] is True and entry["lastError"] is None,
        str(entry),
    )

    # Everything in cooldown still gets tried — refusing to call is not a safe default.
    pool = _pool()
    try:
        pool.run(always_500)
    except speech_pool.SpeechError:
        pass
    check("both resources are now cooling", len(pool.usable()) == 0)
    value, resource = pool.run(lambda r: r.name)
    check(
        "a call is still attempted when every resource is cooling",
        value == "main" and resource.name == "main",
        f"served by {resource.name}",
    )

    # Both genuinely broken: the last real failure is what the caller sees.
    pool = _pool()
    try:
        pool.run(always_500)
    except speech_pool.SpeechError as exc:
        check("every resource failing re-raises the last error", exc.status == 500, str(exc))
    else:
        check("every resource failing re-raises the last error", False, "no error raised")

    empty = speech_pool.Pool("test", [])
    check("an empty pool is unavailable", empty.available() is False)
    try:
        empty.run(lambda r: r)
    except speech_pool.NotConfigured as exc:
        check(
            "an empty pool raises NotConfigured, a SpeechError subclass",
            isinstance(exc, speech_pool.SpeechError),
            str(exc),
        )
    else:
        check("an empty pool raises NotConfigured", False, "no error raised")


def env_shape() -> None:
    print("\n== configuration ==")
    saved = {name: os.environ.get(name) for name in speech_pool._ENV_VARS}  # noqa: SLF001

    def restore() -> None:
        for name, value in saved.items():
            if value is None:
                os.environ.pop(name, None)
            else:
                os.environ[name] = value
        speech_pool.reset()

    try:
        for name in speech_pool._ENV_VARS:  # noqa: SLF001
            os.environ.pop(name, None)
        os.environ["AZURE_SPEECH_KEY"] = "k"
        os.environ["AZURE_SPEECH_REGION"] = "centralus"
        os.environ["AZURE_SPEECH_BACKUP_KEY"] = "k2"  # region missing on purpose
        speech_pool.reset()
        check(
            "a half-configured backup is dropped, not reported as a backup",
            [r.role for r in speech_pool.resources()] == ["primary"],
            str([r.name for r in speech_pool.resources()]),
        )

        os.environ["AZURE_SPEECH_BACKUP_REGION"] = "centralus"
        speech_pool.reset()
        names = [r.name for r in speech_pool.resources()]
        check(
            "two resources sharing one region get distinct names",
            len(set(names)) == 2,
            str(names),
        )

        for name in speech_pool._ENV_VARS:  # noqa: SLF001
            os.environ.pop(name, None)
        speech_pool.reset()
        check("nothing configured means the capability is simply off", speech_pool.is_enabled() is False)
    finally:
        restore()


def live() -> None:
    print("\n== live ==")
    configured = [f"{r.role}:{r.name}({r.region})" for r in speech_pool.resources()]
    print("configured: " + (", ".join(configured) or "nothing"))
    if not speech_pool.is_enabled():
        print("SKIP live checks — no Speech resource configured in this environment")
        return

    try:
        token, region = speech_pool.mint_token()
        check("a token is minted", bool(token) and len(token) > 100, f"region={region} len={len(token)}")
    except speech_pool.SpeechError as exc:
        check("a token is minted", False, str(exc))

    ssml = (
        '<speak version="1.0" xmlns="http://www.w3.org/2001/10/synthesis" xml:lang="en-US">'
        '<voice name="en-US-AvaMultilingualNeural">Failover check.</voice></speak>'
    )
    try:
        audio, resource = speech_pool.synthesize(
            ssml, "audio-24khz-48kbitrate-mono-mp3", user_agent="check-speech-failover"
        )
        check(
            "audio is synthesized",
            len(audio) > 1000,
            f"{len(audio)} bytes from {resource.role}:{resource.name}",
        )
    except speech_pool.SpeechError as exc:
        check("audio is synthesized", False, str(exc))

    # An unknown voice must come back as a 400 the caller can act on, having touched one resource.
    bad = (
        '<speak version="1.0" xmlns="http://www.w3.org/2001/10/synthesis" xml:lang="en-US">'
        '<voice name="en-US-NoSuchVoiceNeural">Failover check.</voice></speak>'
    )
    try:
        speech_pool.synthesize(bad, "audio-24khz-48kbitrate-mono-mp3", user_agent="check-speech-failover")
    except speech_pool.SpeechError as exc:
        check("an unknown voice is a 400, not a failover", exc.status == 400, f"status={exc.status}")
    else:
        check("an unknown voice is a 400, not a failover", False, "it synthesized something")

    print("health: " + str(speech_pool.status()))


def main() -> int:
    load_repo_env()
    unit()
    env_shape()
    live()
    print("\n" + ("ALL PASS" if not FAILURES else f"{len(FAILURES)} FAILURE(S): {FAILURES}"))
    return 1 if FAILURES else 0


if __name__ == "__main__":
    raise SystemExit(main())
