from __future__ import annotations

import pyotp
import pytest


@pytest.fixture(autouse=True)
def _reset_security(client):
    """Baseline the shared seed DB so 2FA/passkey state never leaks across tests."""
    from app.database import SessionLocal
    from app.models import TotpBackupCode, User, WebAuthnCredential

    def wipe():
        db = SessionLocal()
        try:
            db.query(TotpBackupCode).delete()
            db.query(WebAuthnCredential).delete()
            for u in db.query(User).all():
                u.totp_secret = None
                u.totp_enabled = False
                u.totp_confirmed_at = None
                u.totp_last_step = None
                u.mfa_failed_count = 0
                u.mfa_locked_until = None
            db.commit()
        finally:
            db.close()

    wipe()
    yield
    wipe()


def login(client, username="admin", password="change-me"):
    return client.post("/api/auth/login", json={"username": username, "password": password})


def enable_totp(client) -> tuple[str, list[str]]:
    setup = client.post("/api/me/totp/setup")
    assert setup.status_code == 200, setup.text
    secret = setup.json()["secret"]
    assert setup.json()["otpauth_uri"].startswith("otpauth://totp/")
    assert setup.json()["qr_svg"].startswith("data:image/svg+xml")
    code = pyotp.TOTP(secret).now()
    enabled = client.post("/api/me/totp/enable", json={"code": code})
    assert enabled.status_code == 200, enabled.text
    codes = enabled.json()["backup_codes"]
    assert len(codes) == 10
    return secret, codes


def test_setup_requires_login(client):
    assert client.post("/api/me/totp/setup").status_code == 401


def test_enable_and_login_with_totp(client):
    res = login(client)
    assert res.status_code == 200
    assert "mfa_required" not in res.json()  # no 2FA yet

    secret, codes = enable_totp(client)
    status = client.get("/api/me/security").json()
    assert status["totp_enabled"] is True
    assert status["backup_codes_remaining"] == 10

    client.post("/api/auth/logout")

    # Password alone no longer completes the login.
    challenge = login(client)
    assert challenge.status_code == 200, challenge.text
    body = challenge.json()
    assert body["mfa_required"] is True
    assert "totp" in body["methods"]
    # Not yet authenticated.
    assert client.get("/api/auth/me").status_code == 401

    wrong = client.post("/api/auth/mfa", json={"code": "000000"})
    assert wrong.status_code == 401

    good = client.post("/api/auth/mfa", json={"code": pyotp.TOTP(secret).now()})
    assert good.status_code == 200, good.text
    assert good.json()["username"] == "admin"
    assert client.get("/api/auth/me").status_code == 200


def test_login_with_backup_code_consumes_it(client):
    login(client)
    _secret, codes = enable_totp(client)
    client.post("/api/auth/logout")

    login(client)
    first = client.post("/api/auth/mfa", json={"code": codes[0]})
    assert first.status_code == 200, first.text

    remaining = client.get("/api/me/security").json()["backup_codes_remaining"]
    assert remaining == 9

    # The same backup code cannot be reused.
    client.post("/api/auth/logout")
    login(client)
    reuse = client.post("/api/auth/mfa", json={"code": codes[0]})
    assert reuse.status_code == 401


def test_mfa_without_pending_login_is_rejected(client):
    login(client)
    enable_totp(client)
    client.post("/api/auth/logout")
    # No password step performed first.
    assert client.post("/api/auth/mfa", json={"code": "123456"}).status_code == 401


def test_disable_requires_password_and_code(client):
    login(client)
    secret, _codes = enable_totp(client)

    bad_pw = client.post("/api/me/totp/disable", json={"password": "nope", "code": pyotp.TOTP(secret).now()})
    assert bad_pw.status_code == 400

    bad_code = client.post("/api/me/totp/disable", json={"password": "change-me", "code": "000000"})
    assert bad_code.status_code == 400

    ok = client.post("/api/me/totp/disable", json={"password": "change-me", "code": pyotp.TOTP(secret).now()})
    assert ok.status_code == 200, ok.text
    assert client.get("/api/me/security").json()["totp_enabled"] is False

    # Password-only login works again.
    client.post("/api/auth/logout")
    again = login(client)
    assert again.status_code == 200
    assert again.json()["username"] == "admin"


def _other_code(secret: str) -> str:
    """Sechs Ziffern, die in keinem der drei geprüften Zeitschritte gelten."""
    import time

    totp = pyotp.TOTP(secret)
    step = int(time.time()) // 30
    valid = {totp.generate_otp(step + off) for off in (-1, 0, 1)}
    return next(c for c in ("000000", "111111", "222222", "333333") if c not in valid)


def test_totp_code_cannot_be_replayed_at_login(client):
    login(client)
    secret, _codes = enable_totp(client)
    client.post("/api/auth/logout")

    login(client)
    code = pyotp.TOTP(secret).now()
    assert client.post("/api/auth/mfa", json={"code": code}).status_code == 200
    client.post("/api/auth/logout")

    login(client)
    again = client.post("/api/auth/mfa", json={"code": code})
    assert again.status_code == 401, again.text
    assert client.get("/api/auth/me").status_code == 401


def test_mfa_lock_survives_fresh_logins_and_replayed_cookies(client):
    """Der Zähler hängt am Konto: neue Passwort-Anmeldung oder altes Cookie setzen ihn nicht zurück."""
    from app.ratelimit import reset
    from app.routers.auth import MFA_LOCK_AFTER

    login(client)
    secret, codes = enable_totp(client)
    client.post("/api/auth/logout")
    wrong = _other_code(secret)

    login(client)
    fresh_cookie = client.cookies.get("ze_session")
    for attempt in range(MFA_LOCK_AFTER - 1):
        # Vor jedem Versuch das unverbrauchte Cookie der Passwort-Stufe zurückspielen.
        client.cookies.set("ze_session", fresh_cookie)
        res = client.post("/api/auth/mfa", json={"code": wrong})
        assert res.status_code == 401, (attempt, res.text)
    client.cookies.set("ze_session", fresh_cookie)
    locked = client.post("/api/auth/mfa", json={"code": wrong})
    assert locked.status_code == 429, locked.text
    assert "Retry-After" in locked.headers

    # Gesperrt bleibt gesperrt: neue Anmeldung, anderes IP-Budget, richtiger Code, Backup-Code.
    reset()
    login(client)
    assert client.post("/api/auth/mfa", json={"code": pyotp.TOTP(secret).now()}).status_code == 429
    login(client)
    assert client.post("/api/auth/mfa", json={"code": codes[0]}).status_code == 429
    assert client.get("/api/auth/me").status_code == 401

    # Nach Ablauf der Sperre geht die Anmeldung wieder.
    from datetime import timedelta

    from app.auth import now_utc
    from app.database import SessionLocal
    from app.models import AuditEvent, User

    db = SessionLocal()
    try:
        admin = db.query(User).filter(User.username == "admin").one()
        assert db.query(AuditEvent).filter(AuditEvent.action == "login.mfa_locked").count() >= 1
        admin.mfa_locked_until = now_utc() - timedelta(seconds=1)
        db.commit()
    finally:
        db.close()
    login(client)
    assert client.post("/api/auth/mfa", json={"code": pyotp.TOTP(secret).now()}).status_code == 200


def test_successful_mfa_resets_failed_count(client):
    from app.database import SessionLocal
    from app.models import User

    login(client)
    secret, _codes = enable_totp(client)
    client.post("/api/auth/logout")
    login(client)
    assert client.post("/api/auth/mfa", json={"code": _other_code(secret)}).status_code == 401
    assert client.post("/api/auth/mfa", json={"code": pyotp.TOTP(secret).now()}).status_code == 200
    db = SessionLocal()
    try:
        assert db.query(User).filter(User.username == "admin").one().mfa_failed_count == 0
    finally:
        db.close()
