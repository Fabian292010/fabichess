"""Plan API: today's lesson, a single day, mark done, summary."""

from fastapi import APIRouter, HTTPException

from app.core.database import SessionLocal
from app.features.plan.service import TOTAL_DAYS, PlanService, get_day

router = APIRouter()


def _day_body(day: dict, service: PlanService) -> dict:
    body = dict(day)
    body["completed"] = service.is_done(day["day"])
    return body


@router.get("/api/plan")
def plan_summary() -> dict:
    with SessionLocal() as session:
        service = PlanService(session)
        return {
            "total_days": TOTAL_DAYS,
            "completed": service.completed_count(),
            "streak": service.streak(),
            "current_day": service.today()["day"],
        }


@router.get("/api/plan/today")
def plan_today() -> dict:
    with SessionLocal() as session:
        return PlanService(session).today()


@router.get("/api/plan/day/{day}")
def plan_day(day: int) -> dict:
    content = get_day(day)
    if content is None:
        raise HTTPException(status_code=404, detail=f"no plan day {day}")
    with SessionLocal() as session:
        return _day_body(content, PlanService(session))


@router.post("/api/plan/day/{day}/done")
def plan_day_done(day: int) -> dict:
    if get_day(day) is None:
        raise HTTPException(status_code=404, detail=f"no plan day {day}")
    with SessionLocal() as session:
        service = PlanService(session)
        service.mark_done(day)
        return {
            "day": day,
            "completed": service.completed_count(),
            "streak": service.streak(),
        }
