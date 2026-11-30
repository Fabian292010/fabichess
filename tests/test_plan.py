"""Tests for the 84-day plan: content, progress, streak.

The plan is data (plan_days.json), not code: 84 days, month 1 Queen's
Gambit foundations, month 2 king attack, month 3 endgames. Progress
lives in the plan_progress table; the streak counts distinct
completion dates, so marking a day done twice cannot inflate it.
"""

import json
from datetime import date, timedelta
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.core.database import SessionLocal
from app.features.plan.models import PlanProgress
from app.features.plan.service import PlanService
from app.main import app

DATA = Path("app/features/plan/data/plan_days.json")


def _load_days():
    return json.loads(DATA.read_text(encoding="utf-8"))


def test_plan_has_84_days():
    days = _load_days()
    assert len(days) == 84
    assert [d["day"] for d in days] == list(range(1, 85))


def test_day_1_is_queens_gambit_intro():
    days = _load_days()
    day1 = days[0]
    assert day1["day"] == 1
    assert "Gambito de Dama" in day1["title"]
    assert day1["month"] == 1
    assert day1["lesson"]


def test_plan_months_cover_the_three_blocks():
    days = _load_days()
    month1 = [d for d in days if d["month"] == 1]
    month2 = [d for d in days if d["month"] == 2]
    month3 = [d for d in days if d["month"] == 3]
    assert len(month1) == 28 and len(month2) == 28 and len(month3) == 28
    titles1 = " ".join(d["title"] for d in month1)
    assert "Gambito de Dama" in titles1
    titles2 = " ".join(d["title"] for d in month2)
    assert "rey" in titles2.lower()
    titles3 = " ".join(d["title"] for d in month3)
    assert "final" in titles3.lower()


def test_marking_done_twice_does_not_double_streak():
    # Day 42 is used by no other test, so the count change is exact
    # whatever ran before in this shared test database.
    with SessionLocal() as session:
        service = PlanService(session)
        before_count = service.completed_count()
        service.mark_done(42)
        after_first = (service.streak(), service.completed_count())
        service.mark_done(42)
        assert service.streak() == after_first[0]
        assert service.completed_count() == after_first[1]
        assert after_first[1] == before_count + 1


def test_today_returns_first_incomplete_day():
    with SessionLocal() as session:
        service = PlanService(session)
        service.mark_done(40)
        service.mark_done(41)
        done = service.completed_days()
        expected = next(d for d in range(1, 85) if d not in done)
        assert service.today()["day"] == expected


def test_api_today_returns_first_incomplete_day_with_lesson():
    with SessionLocal() as session:
        service = PlanService(session)
        done = service.completed_days()
        expected = next(d for d in range(1, 85) if d not in done)
    with TestClient(app) as client:
        resp = client.get("/api/plan/today")
    assert resp.status_code == 200
    body = resp.json()
    assert body["day"] == expected
    assert body["lesson"]


def test_api_day_1_returns_queens_gambit_intro():
    with TestClient(app) as client:
        resp = client.get("/api/plan/day/1")
    assert resp.status_code == 200
    assert "Gambito de Dama" in resp.json()["title"]


def test_api_mark_done_twice_keeps_count_and_streak():
    # Day 50 is used by no other test, so the count change is exact.
    with TestClient(app) as client:
        before = client.get("/api/plan").json()["completed"]
        first = client.post("/api/plan/day/50/done")
        assert first.status_code == 200
        assert first.json()["completed"] == before + 1
        second = client.post("/api/plan/day/50/done")
        assert second.status_code == 200
        assert second.json()["completed"] == before + 1
        assert second.json()["streak"] == first.json()["streak"]


def test_api_invalid_day_is_404():
    with TestClient(app) as client:
        assert client.get("/api/plan/day/0").status_code == 404
        assert client.get("/api/plan/day/85").status_code == 404
        assert client.post("/api/plan/day/85/done").status_code == 404


def test_streak_counts_consecutive_days():
    # Two completions on consecutive dates -> streak 2; a gap breaks it.
    today = date.today()
    with SessionLocal() as session:
        session.add(
            PlanProgress(day=10, completed_date=(today - timedelta(days=1)).isoformat())
        )
        session.add(PlanProgress(day=11, completed_date=today.isoformat()))
        session.commit()
        assert PlanService(session).streak() == 2
