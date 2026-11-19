"""Verify a hanging ACS resource fails over to the backup instead of parking a thread.

Before: azure-core's default 300s read timeout meant a resource that accepted the connection and then
went quiet held a request thread for five minutes. The App Service runs one worker with 32 threads
for the whole site, so that is a site-wide outage caused by one sick resource - and the pool's
cooldown could not help, because a resource is only marked failed once the call returns.

This drives the real pool with a black-hole primary (accepts TCP, never replies) and a working
backup, and asserts the call fails over quickly rather than hanging.
"""

import socket
import sys
import threading
import time

sys.path.insert(0, r"Q:\src\copilot-worktrees\prototype\phu-ms-ubiquitous-guide\webapp")

import acs_pool  # noqa: E402
from azure.communication.email import EmailClient  # noqa: E402
from azure.core.exceptions import AzureError  # noqa: E402

STOP = threading.Event()
FAILURES: list[str] = []


def check(label: str, ok: bool, extra: str = "") -> None:
    if not ok:
        FAILURES.append(label)
    print(("PASS " if ok else "FAIL ") + label + (f" -> {extra}" if extra else ""))


def blackhole(holder):
    srv = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    srv.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    srv.bind(("127.0.0.1", 0))
    srv.listen(16)
    holder.append(srv.getsockname()[1])
    held = []
    srv.settimeout(0.5)
    while not STOP.is_set():
        try:
            conn, _ = srv.accept()
            held.append(conn)
        except socket.timeout:
            continue
        except OSError:
            break
    for c in held:
        try:
            c.close()
        except OSError:
            pass
    srv.close()


def main() -> int:
    holder = []
    threading.Thread(target=blackhole, args=(holder,), daemon=True).start()
    while not holder:
        time.sleep(0.05)
    port = holder[0]

    # --- 1) The timeout policy is actually applied to a client -------------------------------
    kwargs = acs_pool.client_kwargs()
    check("client_kwargs carries both timeouts",
          "connection_timeout" in kwargs and "read_timeout" in kwargs, str(kwargs))
    check("read timeout is far below the 300s default",
          kwargs["read_timeout"] <= 30, kwargs["read_timeout"])

    dead = f"endpoint=http://127.0.0.1:{port};accesskey=Zm9vYmFyYmF6cXV1eA=="
    client = EmailClient.from_connection_string(dead, **kwargs)
    start = time.time()
    try:
        client.begin_send({
            "senderAddress": "DoNotReply@example.net",
            "recipients": {"to": [{"address": "x@example.com"}]},
            "content": {"subject": "s", "plainText": "b"},
        }).result()
        elapsed = time.time() - start
        check("hang is bounded", False, f"returned after {elapsed:.1f}s")
    except BaseException as exc:  # noqa: BLE001
        elapsed = time.time() - start
        check("a hang now raises quickly", elapsed < 30, f"{type(exc).__name__} after {elapsed:.1f}s")
        check("the error is one the pool fails over on",
              isinstance(exc, acs_pool.FAILOVER_ERRORS), type(exc).__name__)

    # --- 2) The pool actually reaches the backup when the primary hangs ----------------------
    primary = acs_pool.Resource(
        name="deadprimary", role="primary", connection=dead,
        endpoint=f"http://127.0.0.1:{port}", sender="DoNotReply@example.net",
    )
    backup = acs_pool.Resource(
        name="goodbackup", role="backup", connection="endpoint=https://ok.example;accesskey=aaaa",
        endpoint="https://ok.example", sender="DoNotReply@ok.example",
    )
    pool = acs_pool.Pool("verify", [primary, backup])

    served: list[str] = []

    def operation(resource):
        if resource.name == "deadprimary":
            # The real client, against the black hole - the genuine hang, bounded by our policy.
            EmailClient.from_connection_string(resource.connection, **kwargs).begin_send({
                "senderAddress": resource.sender,
                "recipients": {"to": [{"address": "x@example.com"}]},
                "content": {"subject": "s", "plainText": "b"},
            }).result()
            return "primary-should-not-return"
        served.append(resource.name)
        return "delivered-by-backup"

    start = time.time()
    value, resource = pool.run(operation)
    elapsed = time.time() - start
    check("failover produced a result", value == "delivered-by-backup", value)
    check("it was served by the backup", resource.name == "goodbackup", resource.name)
    check("the user waited seconds, not minutes", elapsed < 40, f"{elapsed:.1f}s")

    # --- 3) The dead primary is now skipped, so the next call is fast ------------------------
    start = time.time()
    value2, resource2 = pool.run(operation)
    fast = time.time() - start
    check("primary is in cooldown, second call skips it", fast < 1.0, f"{fast:.2f}s")
    check("second call also served by backup", resource2.name == "goodbackup", resource2.name)

    status = acs_pool.status(pool)
    dead_row = next(r for r in status if r["name"] == "deadprimary")
    check("status reports the primary as unhealthy", dead_row["healthy"] is False, str(dead_row))
    check("status reports a cooldown", dead_row["cooldownSeconds"] > 0, dead_row["cooldownSeconds"])
    check("status explains why", bool(dead_row["lastError"]), dead_row["lastError"])
    check("a hang is NOT flagged as needing a human",
          dead_row["needsAttention"] is False, dead_row["needsAttention"])

    # --- 4) An auth failure is durable: longer cooldown, flagged, and not counted as a backup ----
    from azure.core.exceptions import ClientAuthenticationError

    good = acs_pool.Resource(
        name="worker", role="primary", connection="endpoint=https://a.example;accesskey=aa",
        endpoint="https://a.example", sender="x@a.example",
    )
    denied = acs_pool.Resource(
        name="deniedbackup", role="backup", connection="endpoint=https://b.example;accesskey=bb",
        endpoint="https://b.example", sender="x@b.example",
    )
    pool2 = acs_pool.Pool("auth", [good, denied])
    check("both count as usable before anything is known", len(pool2.usable()) == 2, len(pool2.usable()))

    # Deny the backup the way a disabled subscription does.
    try:
        pool2.run_on(denied, lambda r: (_ for _ in ()).throw(
            ClientAuthenticationError(message="(Denied) Denied by the resource provider.")
        ))
    except ClientAuthenticationError:
        pass

    rows = {r["name"]: r for r in acs_pool.status(pool2)}
    check("denied resource is flagged as needing attention",
          rows["deniedbackup"]["needsAttention"] is True)
    check("denied resource gets the long cooldown",
          rows["deniedbackup"]["cooldownSeconds"] > acs_pool.COOLDOWN_SECONDS,
          f'{rows["deniedbackup"]["cooldownSeconds"]}s vs ordinary {acs_pool.COOLDOWN_SECONDS}s')
    check("a denied backup no longer counts as a backup",
          len(pool2.usable()) == 1, [r.name for r in pool2.usable()])
    check("the working resource is untouched", rows["worker"]["healthy"] is True)

    STOP.set()
    print()
    print("ALL PASS" if not FAILURES else "FAILURES: " + ", ".join(FAILURES))
    return 1 if FAILURES else 0


if __name__ == "__main__":
    sys.exit(main())
