"""설정을 SQLite 파일에 저장하고 읽는다."""
import sqlite3
from contextlib import closing
from dataclasses import dataclass
from datetime import time
from pathlib import Path

DB_PATH = Path(__file__).parent.parent / "settings.db"


@dataclass
class Settings:
    ars_id: str
    routes: list
    walk_min: int
    after_bus_min: int
    arrive_by: time
    start_at: time


class Storage:
    def __init__(self, path=DB_PATH):
        self.path = path
        # 혼자 쓰는 봇이라 설정은 항상 한 줄(id = 1)만 둔다.
        self._execute("""
            CREATE TABLE IF NOT EXISTS settings (
                id INTEGER PRIMARY KEY CHECK (id = 1),
                ars_id TEXT NOT NULL,
                routes TEXT NOT NULL,
                walk_min INTEGER NOT NULL,
                after_bus_min INTEGER NOT NULL,
                arrive_by TEXT NOT NULL,
                start_at TEXT NOT NULL,
                left_on TEXT
            )""")

    def _execute(self, sql, values=()):
        with closing(sqlite3.connect(self.path)) as db, db:
            return db.execute(sql, values).fetchone()

    def load(self):
        row = self._execute("""
            SELECT ars_id, routes, walk_min, after_bus_min, arrive_by, start_at
            FROM settings""")
        if not row:
            return None
        ars_id, routes, walk_min, after_bus_min, arrive_by, start_at = row
        return Settings(ars_id, routes.split(","), walk_min, after_bus_min,
                        time.fromisoformat(arrive_by), time.fromisoformat(start_at))

    def save(self, s):
        """설정을 바꾸면 "나갔어!" 기록도 지워서, 오늘 알림을 다시 받을 수 있게 한다."""
        self._execute("""
            INSERT OR REPLACE INTO settings
            (id, ars_id, routes, walk_min, after_bus_min, arrive_by, start_at, left_on)
            VALUES (1, ?, ?, ?, ?, ?, ?, NULL)""",
            (s.ars_id, ",".join(s.routes), s.walk_min, s.after_bus_min,
             f"{s.arrive_by:%H:%M}", f"{s.start_at:%H:%M}"))

    def mark_left(self, day):
        self._execute("UPDATE settings SET left_on = ?", (day.isoformat(),))

    def has_left(self, day):
        row = self._execute("SELECT left_on FROM settings")
        return bool(row) and row[0] == day.isoformat()
