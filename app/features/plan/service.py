"""The 84-day plan: content is data, progress is a table.

"Today" is the first incomplete day — no start date is needed, and
the plan survives a reinstall as long as the progress table does.
The streak counts consecutive calendar days with at least one
completion, ending today (or yesterday if today is not done yet).
"""

import json
from datetime import date, timedelta
from functools import lru_cache
from pathlib import Path

from app.features.plan.models import PlanProgress

DATA_PATH = Path(__file__).parent / "data" / "plan_days.json"
TOTAL_DAYS = 84


@lru_cache(maxsize=1)
def load_days() -> list[dict]:
    """All 84 days, in order. Cached: the file never changes at runtime."""
    days = json.loads(DATA_PATH.read_text(encoding="utf-8"))
    if len(days) != TOTAL_DAYS:
        raise ValueError(
            f"plan has {len(days)} days, expected {TOTAL_DAYS}"
        )
    return days


def get_day(day: int) -> dict | None:
    if not 1 <= day <= TOTAL_DAYS:
        return None
    return load_days()[day - 1]


class PlanService:
    """Progress + streak over a SQLAlchemy session."""

    def __init__(self, session):
        self.session = session

    def completed_days(self) -> set[int]:
        rows = self.session.query(PlanProgress.day).all()
        return {row[0] for row in rows}

    def completed_count(self) -> int:
        return len(self.completed_days())

    def is_done(self, day: int) -> bool:
        return (
            self.session.query(PlanProgress)
            .filter_by(day=day)
            .first()
            is not None
        )

    def mark_done(self, day: int) -> None:
        """Idempotent: marking a day twice stores one row, one date."""
        if get_day(day) is None:
            raise ValueError(f"no plan day {day}")
        if self.is_done(day):
            return
        self.session.add(
            PlanProgress(day=day, completed_date=date.today().isoformat())
        )
        self.session.commit()

    def today(self) -> dict:
        """First incomplete day (day 84 if all are done), with status."""
        done = self.completed_days()
        day_no = next(
            (d for d in range(1, TOTAL_DAYS + 1) if d not in done),
            TOTAL_DAYS,
        )
        day = dict(get_day(day_no))
        day["completed"] = day_no in done
        day["streak"] = self.streak()
        day["completed_count"] = len(done)
        return day

    def streak(self) -> int:
        """Consecutive days with a completion, ending today/yesterday."""
        dates = {
            row[0]
            for row in self.session.query(
                PlanProgress.completed_date
            ).distinct()
        }
        if not dates:
            return 0
        cursor = date.today()
        if cursor.isoformat() not in dates:
            cursor -= timedelta(days=1)
            if cursor.isoformat() not in dates:
                return 0
        count = 0
        while cursor.isoformat() in dates:
            count += 1
            cursor -= timedelta(days=1)
        return count
