from __future__ import annotations

import json
from datetime import date, datetime
from zoneinfo import ZoneInfo

from app.timecalc import summarize_day
from test_reports import create_person, login
from test_timecalc import _full_week, _p_on, _rounded_model


def _punch(client, user_id: int, kind: str, when: str):
    res = client.post(
        f"/api/hr/users/{user_id}/corrections",
        json={"kind": kind, "local_time": when, "reason": "Testbuchung"},
    )
    assert res.status_code == 200, res.text


def _issues(client, user_id: int) -> dict | None:
    people = client.get("/api/hr/plausibility?month=2026-03").json()["people"]
    return next((p for p in people if p["user"]["id"] == user_id), None)


def test_forgotten_checkout_is_one_hint(client):
    login(client)
    person = create_person(client, "plaus-uwe", "Plaus, Uwe", hired_on="2026-03-06", left_on="2026-03-09")
    # Freitag ohne Gehen, dann normaler Montag.
    _punch(client, person["id"], "in", "2026-03-06T07:00:00")
    _punch(client, person["id"], "in", "2026-03-09T07:00:00")
    _punch(client, person["id"], "out", "2026-03-09T15:30:00")
    found = _issues(client, person["id"])
    assert found["issue_count"] == 1
    (day,) = found["days"]
    assert day["date"] == "2026-03-06"
    assert day["warnings"] == ["checkout_missing"]
    assert day["first_in"] == "07:00"
    assert day["follow_up"] == "2026-03-09"

    _punch(client, person["id"], "out", "2026-03-06T15:30:00")
    assert _issues(client, person["id"]) is None


def test_days_after_forgotten_checkout_stay_quiet():
    punches = [_p_on(date(2026, 8, 24), "in", 7, 0)]
    now = datetime(2026, 8, 31, tzinfo=ZoneInfo("UTC"))
    model = _full_week()
    monday = summarize_day(punches, date(2026, 8, 24), model, now=now)
    tuesday = summarize_day(punches, date(2026, 8, 25), model, now=now)
    assert monday["warnings"] == ["checkout_missing"]
    # Ein Werktag ohne Buchung bleibt ein eigener Hinweis.
    assert tuesday["warnings"] == ["missing_day"]
    assert tuesday["first_in"] is None
    assert tuesday["open"] is False


def test_empty_day_after_forgotten_checkout_loses_no_break():
    """Volle Pause ab 0 Stunden darf den leeren Folgetag nicht ins Minus ziehen."""
    model = _rounded_model(break_mode="full", break_rules=json.dumps([{"after_hours": 0, "minutes": 15}]))
    punches = [_p_on(date(2026, 3, 6), "in", 7)]
    now = datetime(2026, 3, 12, 12, tzinfo=ZoneInfo("UTC"))
    saturday = summarize_day(punches, date(2026, 3, 7), model, now=now, auto_break=True)
    assert (saturday["work_hours"], saturday["delta_hours"], saturday["auto_break_minutes"]) == (0, 0, 0)
    monday = summarize_day(punches, date(2026, 3, 9), model, now=now, auto_break=True)
    assert monday["work_hours"] == 0
    assert monday["delta_hours"] == -monday["soll_hours"]
