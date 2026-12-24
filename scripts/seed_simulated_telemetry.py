"""Fill a DISPOSABLE test stack with simulated telemetry of the last hours.

The browser tests (web/e2e) and screenshots need devices SIM-GREENHOUSE-* and SIM-LAB-* with
measurements. The data is generated, it does not come from sensors.

    python scripts/seed_simulated_telemetry.py --api http://127.0.0.1:18000/api/v1

Administrator credentials: INITIAL_ADMIN_USERNAME / INITIAL_ADMIN_PASSWORD environment variables.
The script stops if the server already knows a device that is not simulated (real data).
"""

import argparse
import math
import random
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from e2e_scenarios import Runner  # noqa: E402

TEST_PREFIXES = ("SIM-", "DEMO-", "E2E-", "WEB-")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--api", required=True, help="API address including /api/v1")
    args = parser.parse_args()
    args.api_container, args.out = "", None
    runner = Runner(args)

    known = runner.api("GET", "/devices?limit=200&include_deleted=true")["items"]
    real = [d["device_uid"] for d in known if not d["device_uid"].upper().startswith(TEST_PREFIXES)]
    if real:
        raise SystemExit(f"Refused: this server has non-simulated devices ({', '.join(real)}). Use a test stack.")

    now = datetime.now(timezone.utc)
    for index, (name, count) in enumerate((("GREENHOUSE", 90), ("LAB", 60))):
        node = runner.node(name)
        runner.event(node, "connected")
        for i in range(count):
            node.measure(
                1,
                start=now - timedelta(minutes=(count - i) * 2),
                temperature=round(22 + index + 1.5 * math.sin(i / 12) + random.uniform(-0.2, 0.2), 2),
                light=round(max(0.0, 300 + index * 120 + 200 * math.sin(i / 20) + random.uniform(-15, 15)), 2),
            )
        errors = node.drain()
        print(f"SIM-{name}: {count} simulated measurements sent, repeated attempts: {len(errors)}")


if __name__ == "__main__":
    main()
