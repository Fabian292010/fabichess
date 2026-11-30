"""Plan progress: one row per completed day.

The streak counts distinct completion dates, so marking the same day
done twice can never inflate it. completed_date is an ISO date
string; the plan content itself lives in plan_days.json (data, not
code).
"""

from sqlalchemy import Column, Integer, String

from app.core.database import Base


class PlanProgress(Base):
    __tablename__ = "plan_progress"

    day = Column(Integer, primary_key=True)
    completed_date = Column(String, nullable=False)  # ISO date, e.g. 2026-11-30
