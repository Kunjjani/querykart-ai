
import os
import sqlite3
import tempfile
import unittest

from datetime import datetime
from pathlib import Path
from unittest.mock import patch
from zoneinfo import ZoneInfo

from llm.rate_limiter import (
    RateLimiter,
    LocalQuotaExceeded
)


class TestQuotaConfiguration(unittest.TestCase):

    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp_dir.cleanup)

        self.root = Path(self.temp_dir.name)
        self.app_root = self.root / "querykart-app"
        self.app_root.mkdir()

        root_patch = patch(
            "llm.rate_limiter.APP_ROOT",
            self.app_root
        )
        root_patch.start()
        self.addCleanup(root_patch.stop)

        env_patch = patch.dict(
            os.environ,
            {"QUERYKART_QUOTA_DB_PATH": ""}
        )
        env_patch.start()
        self.addCleanup(env_patch.stop)

    def test_standalone_path(self):

        limiter = RateLimiter()

        expected = (
            self.app_root
            / ".querykart"
            / "quota.sqlite3"
        ).resolve()

        self.assertEqual(limiter.path, expected)

    def test_standalone_initialization(self):

        limiter = RateLimiter(
            budget=2,
            interval=0
        )

        self.assertFalse(limiter.path.exists())

        self.assertEqual(limiter.reserve(), 1)

        self.assertTrue(limiter.path.is_file())

    def test_explicit_shared_path(self):

        shared = self.root / "shared.sqlite3"
        shared.touch()

        os.environ["QUERYKART_QUOTA_DB_PATH"] = str(shared)

        limiter = RateLimiter()

        self.assertEqual(
            limiter.path,
            shared.resolve()
        )

        self.assertTrue(limiter.require_existing)

    def test_relative_configured_path(self):

        os.environ["QUERYKART_QUOTA_DB_PATH"] = (
            ".querykart/shared.sqlite3"
        )

        limiter = RateLimiter()

        expected = (
            self.app_root
            / ".querykart"
            / "shared.sqlite3"
        ).resolve()

        self.assertEqual(limiter.path, expected)

    def test_missing_shared_database_blocks_request(self):

        missing = self.root / "missing.sqlite3"

        os.environ["QUERYKART_QUOTA_DB_PATH"] = str(missing)

        limiter = RateLimiter(interval=0)

        with self.assertRaises(RuntimeError):
            limiter.reserve()

        self.assertFalse(missing.exists())

    def test_existing_sibling_requires_configuration(self):

        sibling = (
            self.root
            / "querykart-ai"
            / ".querykart"
            / "quota.sqlite3"
        )

        sibling.parent.mkdir(parents=True)
        sibling.touch()

        with self.assertRaises(RuntimeError):
            RateLimiter()

    def test_existing_quota_is_preserved(self):

        shared = self.root / "existing.sqlite3"

        day = datetime.now(
            ZoneInfo("America/Los_Angeles")
        ).date().isoformat()

        with sqlite3.connect(shared) as db:

            db.execute(
                "CREATE TABLE attempts "
                "(day TEXT, ts REAL)"
            )

            db.execute(
                "INSERT INTO attempts VALUES (?, ?)",
                (day, 0)
            )

        os.environ["QUERYKART_QUOTA_DB_PATH"] = str(shared)

        limiter = RateLimiter(
            budget=2,
            interval=0
        )

        self.assertEqual(limiter.reserve(), 2)

        with self.assertRaises(LocalQuotaExceeded):
            limiter.reserve()

        with sqlite3.connect(shared) as db:

            count = db.execute(
                "SELECT COUNT(*) FROM attempts"
            ).fetchone()[0]

        self.assertEqual(count, 2)


if __name__ == "__main__":
    unittest.main()
