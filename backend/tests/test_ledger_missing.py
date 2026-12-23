"""Ohne Stichtag und ohne eigenen Startsaldo gibt es für Mitarbeitende keinen Gesamtsaldo."""

from __future__ import annotations

import re
from datetime import date
from urllib.parse import unquote

import pytest
from test_reports import create_person, login

PASSWORD = "Geheim-99x"


def _login_as(client, username: str) -> None:
    client.post("/api/auth/logout")
    login(client, username, PASSWORD)


def _login_admin(client) -> None:
    client.post("/api/auth/logout")
    login(client)


def _set_ledger(client, day: str | None) -> dict:
    land = client.get("/api/hr/settings").json()["bundesland"]
    res = client.patch("/api/hr/settings", json={"bundesland": land, "ledger_from": day, "confirm_closed": True})
    assert res.status_code == 200, res.text
    return res.json()


@pytest.fixture()
def person(client):
    login(client)
    before = client.get("/api/hr/settings").json()["ledger_from"]
    _set_ledger(client, None)
    row = create_person(
        client,
        "stichtag-anna",
        "Stichtag, Anna",
        web_login=True,
        password=PASSWORD,
        hired_on="2017-03-01",
        transponder_id="STICHTAG1",
    )
    yield row
    _login_admin(client)
    _set_ledger(client, before)
    assert client.delete(f"/api/hr/users/{row['id']}").status_code == 200


def _own_totals(client) -> tuple[float | None, float | None]:
    status = client.get("/api/me/status")
    assert status.status_code == 200, status.text
    assert isinstance(status.json()["flex_hours"], (int, float))
    month = date.today().strftime("%Y-%m")
    days = client.get(f"/api/me/days?month={month}")
    assert days.status_code == 200, days.text
    return status.json()["total_flex_hours"], days.json()["total_flex"]


def test_total_is_hidden_until_a_start_day_exists(client, person):
    _login_as(client, "stichtag-anna")
    assert _own_totals(client) == (None, None)

    # Die Verwaltung sieht den gerechneten Wert weiter.
    _login_admin(client)
    month = date.today().strftime("%Y-%m")
    sheet = client.get(f"/api/hr/users/{person['id']}/days?month={month}").json()
    assert sheet["total_flex"] < -10_000

    today = date.today().isoformat()
    _set_ledger(client, today)
    _login_as(client, "stichtag-anna")
    status_total, days_total = _own_totals(client)
    assert status_total == days_total
    assert -24 <= status_total <= 0


def test_personal_opening_day_is_enough(client, person):
    missing = client.get("/api/hr/settings").json()["ledger_missing_for"]
    assert missing >= 1
    saved = client.patch(
        f"/api/hr/users/{person['id']}/account",
        json={"opening_balance_hours": 5, "opening_balance_on": date.today().isoformat()},
    )
    assert saved.status_code == 200, saved.text
    assert client.get("/api/hr/settings").json()["ledger_missing_for"] == missing - 1
    _login_as(client, "stichtag-anna")
    status_total, _ = _own_totals(client)
    assert status_total is not None


def test_settings_do_not_warn_with_a_start_day(client, person):
    assert _set_ledger(client, date.today().isoformat())["ledger_missing_for"] == 0


def test_terminals_leave_the_total_out(client, person, monkeypatch):
    from app.config import get_config

    cfg = get_config().model_copy(update={"datafox_secret": "test-datafox-secret"})
    monkeypatch.setattr("app.routers.terminals.get_config", lambda: cfg)
    before = client.get("/api/hr/esp-terminal").json()["ok_line2"]
    assert client.patch("/api/hr/esp-terminal", json={"ok_line2": "M{flex_month} G{flex_total}"}).status_code == 200

    def datafox(kind: str, event: str) -> str:
        res = client.post(
            "/api/terminals/datafox",
            data={"k": "test-datafox-secret", "badge": "STICHTAG1", "kind": kind, "df_id": event},
        )
        assert res.status_code == 200, res.text
        fields = dict(part.split("=", 1) for part in res.text.split("&"))
        return unquote(fields["df_msg"], encoding="iso-8859-1").split(",")[0]

    def esp(event: str) -> str:
        res = client.post(
            "/api/terminals/esp/punch",
            json={"badge": "STICHTAG1", "event_id": event},
            headers={"Authorization": "Bearer test-esp-secret"},
        )
        assert res.status_code == 200, res.text
        assert res.json()["ok"] is True, res.text
        return res.json()["line2"]

    try:
        assert "/" not in datafox("in", "stichtag-1")
        assert re.fullmatch(r"M[+-]?\d+:\d\d G", esp("stichtag-esp-1"))

        _set_ledger(client, date.today().isoformat())
        assert re.search(r"\d:\d\d/[+-]?\d+:\d\d$", datafox("in", "stichtag-2"))
        assert re.fullmatch(r"M[+-]?\d+:\d\d G[+-]?\d+:\d\d", esp("stichtag-esp-2"))
    finally:
        client.patch("/api/hr/esp-terminal", json={"ok_line2": before})
