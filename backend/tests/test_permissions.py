from __future__ import annotations


def login(client, username="admin", password="change-me"):
    res = client.post("/api/auth/login", json={"username": username, "password": password})
    assert res.status_code == 200, res.text
    return res.json()


def users_by_name(client) -> dict:
    res = client.get("/api/hr/users")
    assert res.status_code == 200, res.text
    return {u["username"]: u for u in res.json()}


def test_hr_cannot_self_promote_to_admin(client):
    me = login(client, "personal")
    assert me["role"] == "hr"
    res = client.patch(f"/api/hr/users/{me['id']}/account", json={"role": "admin"})
    assert res.status_code == 403
    assert "Rollen" in res.json()["detail"]
    again = client.get("/api/auth/me")
    assert again.status_code == 200
    assert again.json()["role"] == "hr"
    smtp = client.get("/api/hr/smtp")
    assert smtp.status_code == 403
    settings = client.get("/api/hr/users")
    assert settings.status_code == 200
    mine = next(u for u in settings.json() if u["id"] == me["id"])
    assert mine["role"] == "hr"


def test_hr_cannot_change_role_password_active_or_web_login(client):
    login(client, "personal")
    people = users_by_name(client)
    target = people["mitarbeiter"]
    role = client.patch(f"/api/hr/users/{target['id']}/account", json={"role": "admin"})
    assert role.status_code == 403
    active = client.patch(f"/api/hr/users/{target['id']}/account", json={"active": False})
    assert active.status_code == 403
    password = client.patch(f"/api/hr/users/{target['id']}/account", json={"password": "Geheim-99"})
    assert password.status_code == 403
    web = client.patch(f"/api/hr/users/{target['id']}/settings", json={"web_login": False})
    assert web.status_code == 403
    login(client, "admin")
    check = users_by_name(client)["mitarbeiter"]
    assert check["role"] == "employee"
    assert check["active"] is True
    assert check["web_login"] is True


def test_hr_can_update_personnel_fields_and_create_employee(client):
    login(client, "personal")
    people = users_by_name(client)
    target = people["mitarbeiter"]
    res = client.patch(
        f"/api/hr/users/{target['id']}/account",
        json={"display_name": "Max Personal"},
    )
    assert res.status_code == 200, res.text
    assert res.json()["display_name"] == "Personal, Max"
    assert res.json()["role"] == "employee"
    models = client.get("/api/hr/work-models").json()
    created = client.post(
        "/api/hr/users",
        json={
            "username": "neu-hr",
            "display_name": "Neue Person",
            "role": "employee",
            "work_model_id": models[0]["id"],
            "web_login": False,
        },
    )
    assert created.status_code == 200, created.text
    assert created.json()["role"] == "employee"
    assert created.json()["web_login"] is False
    assert created.json()["active"] is True


def test_hr_cannot_create_admin_or_enable_web_login(client):
    login(client, "personal")
    models = client.get("/api/hr/work-models").json()
    as_admin = client.post(
        "/api/hr/users",
        json={
            "username": "fake-admin",
            "display_name": "Fake Admin",
            "role": "admin",
            "password": "Geheim-99",
            "work_model_id": models[0]["id"],
            "web_login": True,
        },
    )
    assert as_admin.status_code == 403
    with_web = client.post(
        "/api/hr/users",
        json={
            "username": "web-hr",
            "display_name": "Web HR",
            "role": "employee",
            "work_model_id": models[0]["id"],
            "web_login": True,
        },
    )
    assert with_web.status_code == 403
    with_pw = client.post(
        "/api/hr/users",
        json={
            "username": "pw-hr",
            "display_name": "PW HR",
            "role": "employee",
            "password": "Geheim-99",
            "work_model_id": models[0]["id"],
            "web_login": False,
        },
    )
    assert with_pw.status_code == 403


def test_hr_cannot_patch_legacy_user_role(client):
    login(client, "personal")
    people = users_by_name(client)
    target = people["mitarbeiter"]
    res = client.patch(
        f"/api/hr/users/{target['id']}",
        json={
            "username": target["username"],
            "display_name": target["display_name"],
            "role": "admin",
            "active": True,
            "web_login": True,
        },
    )
    assert res.status_code == 403


def test_last_admin_cannot_demote_or_deactivate_self(client):
    me = login(client)
    assert me["role"] == "admin"
    others = [
        u
        for u in client.get("/api/hr/users").json()
        if u["role"] == "admin" and u["active"] and u["id"] != me["id"]
    ]
    for other in others:
        res = client.patch(f"/api/hr/users/{other['id']}/account", json={"role": "hr"})
        assert res.status_code == 200, res.text
    demote = client.patch(f"/api/hr/users/{me['id']}/account", json={"role": "hr"})
    assert demote.status_code == 400
    assert "letzte Administrator" in demote.json()["detail"]
    deactivate = client.patch(f"/api/hr/users/{me['id']}/account", json={"active": False})
    assert deactivate.status_code == 400
    still = client.get("/api/auth/me")
    assert still.json()["role"] == "admin"
    assert still.json()["active"] is True


def test_admin_can_demote_when_another_admin_exists(client):
    login(client)
    models = client.get("/api/hr/work-models").json()
    created = client.post(
        "/api/hr/users",
        json={
            "username": "zweit-admin",
            "display_name": "Zweiter Admin",
            "role": "admin",
            "password": "Zweit-Admin-99",
            "work_model_id": models[0]["id"],
            "web_login": True,
        },
    )
    assert created.status_code == 200, created.text
    demote = client.patch(f"/api/hr/users/{created.json()['id']}/account", json={"role": "hr"})
    assert demote.status_code == 200, demote.text
    assert demote.json()["role"] == "hr"
    smtp = client.get("/api/hr/smtp")
    assert smtp.status_code == 200
    client.post("/api/auth/logout")
    other = login(client, "zweit-admin", "Zweit-Admin-99")
    assert other["role"] == "hr"
    assert client.get("/api/hr/smtp").status_code == 403


def test_employee_cannot_use_hr_user_api(client):
    login(client, "erika")
    res = client.get("/api/hr/users")
    assert res.status_code == 403
    patch = client.patch("/api/hr/users/1/account", json={"role": "admin"})
    assert patch.status_code == 403


def test_hr_cannot_change_bundesland_admin_can(client):
    login(client, "personal")
    denied = client.patch("/api/hr/settings", json={"bundesland": "BY"})
    assert denied.status_code == 403
    login(client)
    allowed = client.patch("/api/hr/settings", json={"bundesland": "BY"})
    assert allowed.status_code == 200, allowed.text
    assert allowed.json()["bundesland"] == "BY"


def test_admin_can_change_role_and_web_login(client):
    login(client)
    models = client.get("/api/hr/work-models").json()
    created = client.post(
        "/api/hr/users",
        json={
            "username": "rolle-ziel",
            "display_name": "Rolle Ziel",
            "role": "employee",
            "password": "Rolle-Ziel-99",
            "work_model_id": models[0]["id"],
            "web_login": True,
        },
    )
    assert created.status_code == 200, created.text
    user_id = created.json()["id"]
    res = client.patch(f"/api/hr/users/{user_id}/settings", json={"web_login": False})
    assert res.status_code == 200, res.text
    assert res.json()["web_login"] is False
    promote = client.patch(f"/api/hr/users/{user_id}/account", json={"role": "supervisor"})
    assert promote.status_code == 200, promote.text
    assert promote.json()["role"] == "supervisor"
    assert promote.json()["web_login"] is True


def test_hr_cannot_delete_user(client):
    login(client, "personal")
    people = users_by_name(client)
    res = client.delete(f"/api/hr/users/{people['mitarbeiter']['id']}")
    assert res.status_code == 403


def test_admin_deletes_person_and_their_punches(client):
    login(client)
    models = client.get("/api/hr/work-models").json()
    created = client.post(
        "/api/hr/users",
        json={
            "username": "weg-mit",
            "display_name": "Weg Damit",
            "role": "employee",
            "work_model_id": models[0]["id"],
            "web_login": False,
            "hired_on": "2026-01-01",
        },
    )
    assert created.status_code == 200, created.text
    user_id = created.json()["id"]
    booked = client.put(
        f"/api/hr/users/{user_id}/days/2026-08-07",
        json={"reason": "Testdaten", "punches": [{"kind": "in", "time": "08:00"}, {"kind": "out", "time": "16:00"}]},
    )
    assert booked.status_code == 200, booked.text
    deleted = client.delete(f"/api/hr/users/{user_id}")
    assert deleted.status_code == 200, deleted.text
    assert client.get(f"/api/hr/users/{user_id}/days?month=2026-08").status_code == 404
    names = {u["username"] for u in client.get("/api/hr/users").json()}
    assert "weg-mit" not in names


def test_admin_cannot_set_short_password(client):
    login(client)
    models = client.get("/api/hr/work-models").json()
    created = client.post(
        "/api/hr/users",
        json={
            "username": "kurz-pw",
            "display_name": "Kurz Pw",
            "role": "employee",
            "password": "x",
            "work_model_id": models[0]["id"],
            "web_login": True,
        },
    )
    assert created.status_code == 422
    people = users_by_name(client)
    target = people["mitarbeiter"]
    patched = client.patch(
        f"/api/hr/users/{target['id']}",
        json={
            "username": target["username"],
            "display_name": target["display_name"],
            "role": "employee",
            "active": True,
            "web_login": True,
            "password": "y",
        },
    )
    assert patched.status_code == 422


def test_supervisor_reviews_but_manages_nothing(client):
    login(client)
    models = client.get("/api/hr/work-models").json()
    created = client.post(
        "/api/hr/users",
        json={
            "username": "vor-gesetzt",
            "display_name": "Vor Gesetzt",
            "role": "supervisor",
            "password": "Supervisor-99",
            "work_model_id": models[0]["id"],
            "web_login": True,
        },
    )
    assert created.status_code == 200, created.text
    people = users_by_name(client)
    target = people["mitarbeiter"]
    seeded = client.patch(
        f"/api/hr/users/{target['id']}/account",
        json={"birthday": "1990-05-06"},
    )
    assert seeded.status_code == 200, seeded.text
    chip = client.patch(
        f"/api/hr/users/{target['id']}/settings",
        json={"transponder_id": "SUPCHIP"},
    )
    assert chip.status_code == 200, chip.text
    client.post("/api/auth/logout")

    me = login(client, "vor-gesetzt", "Supervisor-99")
    assert me["role"] == "supervisor"
    listed = client.get("/api/hr/users")
    assert listed.status_code == 200, listed.text
    other = next(u for u in listed.json() if u["username"] == "mitarbeiter")
    assert other["email"] is None
    assert other["birthday"] is None
    assert other["transponder_id"] is None
    assert other["display_name"]
    assert client.get(f"/api/hr/users/{target['id']}/days?month=2026-08").status_code == 200
    assert client.get("/api/hr/plausibility?month=2026-08").status_code == 200
    assert client.get("/api/hr/balances?month=2026-08").status_code == 200
    correction = client.post(
        f"/api/hr/users/{target['id']}/corrections",
        json={"kind": "in", "local_time": "2026-08-07T08:00:00", "reason": "Supervisor-Test"},
    )
    assert correction.status_code == 200, correction.text

    assert client.post("/api/hr/users", json={"username": "x", "display_name": "X"}).status_code == 403
    assert client.patch(f"/api/hr/users/{target['id']}/account", json={"display_name": "Y"}).status_code == 403
    assert client.get("/api/hr/export.csv?month=2026-08").status_code == 403
    assert client.get("/api/hr/audit").status_code == 403
    assert client.get("/api/hr/reports/sick-days?year=2026").status_code == 403
    assert client.get("/api/hr/reports/journal?month=2026-08").status_code == 403


def test_unknown_roles_rejected_on_create_and_patch(client):
    login(client)
    models = client.get("/api/hr/work-models").json()
    created = client.post(
        "/api/hr/users",
        json={
            "username": "falsche-rolle",
            "display_name": "Falsche Rolle",
            "role": "gott",
            "work_model_id": models[0]["id"],
        },
    )
    assert created.status_code == 400
    people = users_by_name(client)
    target = people["mitarbeiter"]
    patched = client.patch(
        f"/api/hr/users/{target['id']}",
        json={
            "username": target["username"],
            "display_name": target["display_name"],
            "role": "root",
            "active": True,
        },
    )
    assert patched.status_code == 400
    account = client.patch(
        f"/api/hr/users/{target['id']}/account",
        json={"role": "superuser"},
    )
    assert account.status_code == 400


def test_admin_cannot_delete_self(client):
    me = login(client)
    res = client.delete(f"/api/hr/users/{me['id']}")
    assert res.status_code == 400
    assert "eigene Konto" in res.json()["detail"]


def _hr_user_write(user: dict, **changes) -> dict:
    body = {
        "username": user["username"],
        "display_name": user["display_name"],
        "email": user["email"],
        "role": user["role"],
        "active": user["active"],
        "work_model_id": user["work_model_id"],
    }
    body.update(changes)
    return body


def test_hr_cannot_take_over_account_via_email_or_access_mail(client, outbox):
    """Personal darf nicht die E-Mail eines Kontos umbiegen und sich den Link schicken."""
    from app.database import SessionLocal
    from app.models import OrgSettings

    db = SessionLocal()
    try:
        row = db.get(OrgSettings, 1)
        row.smtp_configured = True
        row.smtp_enabled = True
        row.smtp_host = "smtp.test"
        row.smtp_from = "zeit@test.local"
        db.commit()
    finally:
        db.close()
    try:
        login(client, "personal")
        people = users_by_name(client)
        admin = people["admin"]
        employee = people["mitarbeiter"]
        for target in (admin, employee):
            uid = target["id"]
            mail = client.patch(f"/api/hr/users/{uid}/account", json={"email": "angreifer@example.com"})
            assert mail.status_code == 403, mail.text
            name = client.patch(f"/api/hr/users/{uid}/account", json={"username": "umbenannt"})
            assert name.status_code == 403, name.text
            full = client.patch(f"/api/hr/users/{uid}", json=_hr_user_write(target, email="angreifer@example.com"))
            assert full.status_code == 403, full.text
            invite = client.post(f"/api/hr/users/{uid}/access-mail")
            assert invite.status_code == 403, invite.text
            # Unveränderte Anmeldedaten mitzuschicken bleibt erlaubt (so speichert das Formular).
            same = client.patch(
                f"/api/hr/users/{uid}/account",
                json={"username": target["username"], "email": target["email"]},
            )
            assert same.status_code == 200, same.text
        assert outbox == []
        after = users_by_name(client)
        assert after["admin"]["email"] == admin["email"]
        assert after["admin"]["username"] == "admin"
        assert after["mitarbeiter"]["email"] == employee["email"]

        login(client, "admin")
        sent = client.post(f"/api/hr/users/{employee['id']}/access-mail")
        assert sent.status_code == 200, sent.text
        assert len(outbox) == 1
    finally:
        db = SessionLocal()
        try:
            row = db.get(OrgSettings, 1)
            row.smtp_configured = False
            row.smtp_enabled = False
            db.commit()
        finally:
            db.close()


def test_hr_may_change_own_email_and_terminal_only_accounts(client):
    me = login(client, "personal")
    own = client.patch(f"/api/hr/users/{me['id']}/account", json={"email": "personal-neu@example.com"})
    assert own.status_code == 200, own.text
    back = client.patch(f"/api/hr/users/{me['id']}/account", json={"email": "personal@localhost"})
    assert back.status_code == 200, back.text

    models = client.get("/api/hr/work-models").json()
    created = client.post(
        "/api/hr/users",
        json={
            "username": "nur-terminal",
            "display_name": "Nur Terminal",
            "role": "employee",
            "work_model_id": models[0]["id"],
            "web_login": False,
        },
    )
    assert created.status_code == 200, created.text
    uid = created.json()["id"]
    mail = client.patch(f"/api/hr/users/{uid}/account", json={"email": "terminal@example.com"})
    assert mail.status_code == 200, mail.text
    login(client, "admin")
    assert client.delete(f"/api/hr/users/{uid}").status_code == 200


def test_patch_user_rejects_taken_username(client):
    login(client, "admin")
    people = users_by_name(client)
    res = client.patch(
        f"/api/hr/users/{people['erika']['id']}",
        json=_hr_user_write(people["erika"], username="mitarbeiter"),
    )
    assert res.status_code == 409, res.text
