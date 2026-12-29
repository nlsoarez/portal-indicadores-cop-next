"""Read-only portal PostgreSQL readiness and pool diagnostics.

Safe for a production VPS: no schema initialization or writes, no credentials.
Usage inside the portal container:
    python deploy/hostinger/db-health.py
"""
from __future__ import annotations

import json
import sys

from src.infrastructure.database import (
    database_health_check,
    persistence_diagnostics,
    pool_statistics,
)


def main() -> int:
    health = database_health_check()
    config = persistence_diagnostics()
    report = {
        **health,
        "database_configured": bool(config["database_url_detected"] or config["postgres_url_detected"]),
        "pool_max_size": config["pool_max_size"],
        "pool_min_size": config["pool_min_size"],
        "pool_wait_seconds": config["pool_wait_seconds"],
        "pool": pool_statistics(),
    }
    print(json.dumps(report, indent=2, ensure_ascii=False))
    return 0 if health["status"] == "online" else 1


if __name__ == "__main__":
    sys.exit(main())
