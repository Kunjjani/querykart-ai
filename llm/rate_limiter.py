"""Conservative local request budget shared by chatbot and benchmark."""
import sqlite3
import time
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

STATE_PATH = Path(__file__).resolve().parent.parent / '.querykart' / 'quota.sqlite3'
DAILY_BUDGET = 10
MIN_INTERVAL = 20

class LocalQuotaExceeded(Exception):
    pass

class RateLimiter:
    def __init__(self, path=STATE_PATH, budget=DAILY_BUDGET, interval=MIN_INTERVAL):
        self.path = Path(path)
        self.budget = budget
        self.interval = interval

    def reserve(self):
        """Charge before sending; failed requests count conservatively."""
        self.path.parent.mkdir(parents=True, exist_ok=True)
        while True:
            with sqlite3.connect(self.path, timeout=30) as db:
                db.execute('CREATE TABLE IF NOT EXISTS attempts (day TEXT, ts REAL)')
                db.execute('BEGIN IMMEDIATE')
                now = time.time()
                day = datetime.fromtimestamp(now, ZoneInfo('America/Los_Angeles')).date().isoformat()
                count = db.execute('SELECT COUNT(*) FROM attempts WHERE day=?', (day,)).fetchone()[0]
                if count >= self.budget:
                    raise LocalQuotaExceeded(f'Local daily budget reached ({count}/{self.budget}).')
                last = db.execute('SELECT MAX(ts) FROM attempts').fetchone()[0]
                delay = max(0, self.interval - (now - last)) if last is not None else 0
                if delay == 0:
                    db.execute('INSERT INTO attempts VALUES (?, ?)', (day, now))
                    return count + 1
            time.sleep(delay)
