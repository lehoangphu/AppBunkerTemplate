"""Print recent installed Timer introduction traces in run and sequence order.

Run from ``webapp`` with the production database variables in the environment::

    python tools\\read_timer_intro_traces.py --hours 6
"""

from __future__ import annotations

import argparse
import json
import os
import sys
from collections import defaultdict
from datetime import datetime, timedelta, timezone

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import telemetry  # noqa: E402
from timer import diagnostics  # noqa: E402


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--hours", type=float, default=24.0)
    parser.add_argument("--limit", type=int, default=500)
    args = parser.parse_args()
    if args.hours <= 0:
        parser.error("--hours must be positive")

    since = datetime.now(timezone.utc) - timedelta(hours=args.hours)
    rows = telemetry.recent_events("timer", diagnostics.EVENT, since, limit=args.limit)
    traces: dict[str, list[dict]] = defaultdict(list)
    for row in rows:
        meta = row.get("meta") or {}
        trace = meta.get("trace")
        if isinstance(trace, str):
            traces[trace].append({**meta, "createdAt": row.get("createdAt")})

    ordered = sorted(
        traces.items(),
        key=lambda item: max((point.get("createdAt") or "") for point in item[1]),
        reverse=True,
    )
    output = []
    for trace, points in ordered:
        points.sort(key=lambda point: (point.get("seq", 10_000), point.get("createdAt") or ""))
        output.append({"trace": trace, "points": points})
    print(json.dumps(output, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
