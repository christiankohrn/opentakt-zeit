from __future__ import annotations

from datetime import date, timedelta

from test_reports import create_person, login

PASSWORD = "Geheim-99x"


def _monday() -> date:
    """Montag im nächsten Februar: keine gesetzlichen Feiertage in der Nähe."""
    day = date(date.today().year + 1, 2, 1)
    while day.weekday() != 0:
        day += timedelta(days=1)
    return day


def _person(client, username: str, **extra) -> dict:
    login(client)
    person = create_person(
        client,
        username,
        f"Antrag, {username}",
        web_login=True,
        password=PASSWORD,
        hired_on="2025-01-01",
        vacation_days_year=30,
        **extra,
    )
    _switch(client, username)
    return person


def _switch(client, username: str | None = None) -> None:
    client.post("/api/auth/logout")
    if username is None:
        login(client)
    else:
        login(client, username, PASSWORD)


def _ask(client, start: date, end: date, note: str = ""):
    return client.post(
        "/api/me/vacation-requests", json={"start": start.isoformat(), "end": end.isoformat(), "note": note}
    )


def test_request_approve_books_only_working_days(client):
    person = _person(client, "antrag-eva")
    monday = _monday()
    # Freitag bis Montag: das Wochenende kostet nichts.
    friday = monday + timedelta(days=4)
    end = monday + timedelta(days=7)
    created = _ask(client, friday, end, "Familie")
    assert created.status_code == 201, created.text
    assert created.json()["days"] == 2
    preview = client.get(f"/api/me/vacation-preview?start={friday}&end={end}").json()
    assert preview["days"] == 2

    assert client.get("/api/hr/vacation-requests").status_code == 403
    assert client.post(f"/api/hr/vacation-requests/{created.json()['id']}/approve", json={}).status_code == 403

    _switch(client)
    (row,) = [r for r in client.get("/api/hr/vacation-requests").json() if r["user_id"] == person["id"]]
    assert row["note"] == "Familie"
    assert row["remaining_after"] == 28
    assert client.get("/api/hr/vacation-requests/count").json()["open"] >= 1
    res = client.post(f"/api/hr/vacation-requests/{row['id']}/approve", json={})
    assert res.status_code == 200, res.text
    assert res.json()["days"] == 2
    again = client.post(f"/api/hr/vacation-requests/{row['id']}/approve", json={})
    assert again.status_code == 409
    ledger = client.get(f"/api/hr/users/{person['id']}/ledger?year={monday.year}").json()
    assert [d["day"] for d in ledger["vacation_days"]] == [friday.isoformat(), end.isoformat()]
    assert ledger["vacation_remaining"] == 28

    _switch(client, "antrag-eva")
    mine = client.get(f"/api/me/vacation?year={monday.year}").json()
    assert mine["remaining"] == 28
    assert mine["requests"][0]["status"] == "approved"
    assert mine["upcoming"] == [{"start": friday.isoformat(), "end": end.isoformat(), "days": 2}]


def test_reject_needs_reason_and_books_nothing(client):
    person = _person(client, "antrag-ben")
    monday = _monday()
    request_id = _ask(client, monday, monday).json()["id"]
    _switch(client)
    assert client.post(f"/api/hr/vacation-requests/{request_id}/reject", json={"reason": ""}).status_code == 422
    assert client.post(f"/api/hr/vacation-requests/{request_id}/reject", json={"reason": "Inventur"}).status_code == 200
    assert client.get(f"/api/hr/users/{person['id']}/ledger?year={monday.year}").json()["vacation_days"] == []
    _switch(client, "antrag-ben")
    mine = client.get(f"/api/me/vacation?year={monday.year}").json()
    assert (mine["requests"][0]["status"], mine["requests"][0]["decision_note"]) == ("rejected", "Inventur")


def test_withdraw_only_own_open_request(client):
    _person(client, "antrag-cem")
    monday = _monday()
    request_id = _ask(client, monday, monday).json()["id"]
    _person(client, "antrag-dora")
    assert client.delete(f"/api/me/vacation-requests/{request_id}").status_code == 404
    _switch(client, "antrag-cem")
    assert client.delete(f"/api/me/vacation-requests/{request_id}").status_code == 200
    assert client.delete(f"/api/me/vacation-requests/{request_id}").status_code == 409
    assert client.get("/api/me/vacation").json()["requests"] == []


def test_invalid_requests_are_refused(client):
    _person(client, "antrag-finn")
    monday = _monday()
    assert _ask(client, monday, monday - timedelta(days=1)).status_code == 400
    assert _ask(client, date.today() - timedelta(days=3), date.today()).status_code == 400
    weekend = monday + timedelta(days=5)
    assert _ask(client, weekend, weekend + timedelta(days=1)).status_code == 400
    assert _ask(client, monday, monday + timedelta(days=2)).status_code == 201
    assert _ask(client, monday + timedelta(days=1), monday + timedelta(days=4)).status_code == 409


def test_approve_does_not_overwrite_other_absence(client):
    person = _person(client, "antrag-gil")
    monday = _monday()
    request_id = _ask(client, monday, monday + timedelta(days=1)).json()["id"]
    _switch(client)
    sick = client.post(
        f"/api/hr/users/{person['id']}/absences",
        json={"kind": "sick", "start": monday.isoformat(), "end": monday.isoformat()},
    )
    assert sick.status_code == 200
    res = client.post(f"/api/hr/vacation-requests/{request_id}/approve", json={})
    assert res.status_code == 409
    assert "Krankheit" in res.json()["detail"]
    open_ids = [r["id"] for r in client.get("/api/hr/vacation-requests").json()]
    assert request_id in open_ids


def test_nobody_but_admin_decides_own_request(client):
    _person(client, "antrag-hr", role="hr")
    monday = _monday()
    request_id = _ask(client, monday, monday).json()["id"]
    (row,) = [r for r in client.get("/api/hr/vacation-requests").json() if r["id"] == request_id]
    assert row["own"] is True
    assert client.post(f"/api/hr/vacation-requests/{request_id}/approve", json={}).status_code == 403
    assert client.post(f"/api/hr/vacation-requests/{request_id}/reject", json={"reason": "nein"}).status_code == 403


def test_delete_person_with_request(client):
    person = _person(client, "antrag-ida")
    monday = _monday()
    assert _ask(client, monday, monday).status_code == 201
    _switch(client)
    res = client.delete(f"/api/hr/users/{person['id']}")
    assert res.status_code == 200, res.text
