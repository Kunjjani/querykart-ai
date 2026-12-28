
"""Conservative local API quota protection for QueryKart AI."""
import os
import sqlite3
import time
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo
from dotenv import load_dotenv


APP_ROOT = Path(__file__).resolve().parent.parent

load_dotenv(APP_ROOT / ".env")

DAILY_BUDGET = 10
MIN_INTERVAL = 20


def resolve_quota_path():
    """Resolve the configured or standalone quota database."""

    configured_path = os.getenv(
        "QUERYKART_QUOTA_DB_PATH", ""
    ).strip()

    if configured_path:
        path = Path(configured_path).expanduser()

        if not path.is_absolute():
            path = APP_ROOT / path

        return path.resolve()

    # Protect existing two-worktree development setups.
    sibling_path = (
        APP_ROOT.parent
        / "querykart-ai"
        / ".querykart"
        / "quota.sqlite3"
    ).resolve()

    local_path = (
        APP_ROOT / ".querykart" / "quota.sqlite3"
    ).resolve()

    if sibling_path != local_path and sibling_path.is_file():
        raise RuntimeError(
            "Existing sibling quota database detected. "
            "Configure QUERYKART_QUOTA_DB_PATH explicitly "
            "before making live API requests."
        )

    return local_path


class LocalQuotaExceeded(Exception):
    """Raised when the local daily request budget is exhausted."""

    pass


class RateLimiter:

    def __init__(
        self,
        path=None,
        budget=DAILY_BUDGET,
        interval=MIN_INTERVAL
    ):

        if budget <= 0:
            raise ValueError("Budget must be positive.")

        if interval < 0:
            raise ValueError("Interval cannot be negative.")

        self.require_existing = False

        if path is None:

            self.path = resolve_quota_path()

            self.require_existing = bool(
                os.getenv(
                    "QUERYKART_QUOTA_DB_PATH", ""
                ).strip()
            )

        else:
            # Explicit paths support isolated testing.
            self.path = Path(path).resolve()

        self.budget = budget
        self.interval = interval

    def reserve(self):
        """Reserve an attempt before sending an API request."""

        if self.require_existing and not self.path.is_file():
            raise RuntimeError(
                "Configured quota database is missing. "
                "API request blocked."
            )

        self.path.parent.mkdir(
            parents=True,
            exist_ok=True
        )

        while True:

            with sqlite3.connect(
                self.path,
                timeout=30
            ) as db:

                db.execute(
                    "CREATE TABLE IF NOT EXISTS attempts "
                    "(day TEXT, ts REAL)"
                )

                db.execute("BEGIN IMMEDIATE")

                now = time.time()

                day = datetime.fromtimestamp(
                    now,
                    ZoneInfo("America/Los_Angeles")
                ).date().isoformat()

                count = db.execute(
                    "SELECT COUNT(*) FROM attempts WHERE day=?",
                    (day,)
                ).fetchone()[0]

                if count >= self.budget:
                    raise LocalQuotaExceeded(
                        f"Local daily budget reached "
                        f"({count}/{self.budget})."
                    )

                last = db.execute(
                    "SELECT MAX(ts) FROM attempts"
                ).fetchone()[0]

                delay = (
                    max(0, self.interval - (now - last))
                    if last is not None
                    else 0
                )

                if delay == 0:

                    db.execute(
                        "INSERT INTO attempts VALUES (?, ?)",
                        (day, now)
                    )

                    return count + 1

            time.sleep(delay)
