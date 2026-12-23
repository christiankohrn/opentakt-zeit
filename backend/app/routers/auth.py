import json
import threading
from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Depends, HTTPException, Request
from sqlalchemy import func, select
from sqlalchemy.orm import Session
from webauthn import options_to_json
from webauthn.helpers import bytes_to_base64url

from app.auth import authenticate, bump_session_rev, current_user, normalize_username, now_utc, write_session
from app.database import get_db
from app.mail import (
    RESET_RESEND_MINUTES,
    find_local_user,
    lookup_mail_token,
    recent_unused_token,
    send_access_mail,
)
from app.models import AuditEvent, User, WebAuthnCredential
from app.ratelimit import (
    FORGOT_MAX,
    FORGOT_WINDOW,
    LOGIN_MAX,
    LOGIN_WINDOW,
    MFA_MAX,
    MFA_WINDOW,
    PASSKEY_MAX,
    PASSKEY_OPTIONS_MAX,
    PASSKEY_OPTIONS_WINDOW,
    PASSKEY_WINDOW,
    TOKEN_MAX,
    TOKEN_WINDOW,
    attempt,
    check,
    clear,
    client_key,
    record,
)
from app.schemas import (
    ForgotIn,
    LoginIn,
    MfaRequiredOut,
    MfaVerifyIn,
    PasskeyAuthOptionsIn,
    PasskeyAuthVerifyIn,
    ResetIn,
    ResetInfoOut,
    UserOut,
)
from app.security import hash_password
from app.security_policy import self_out
from app.totp import backup_codes_remaining, consume_backup_code, matching_step
from app.webauthn_auth import authentication_options, credential_raw_id, verify_authentication

router = APIRouter(prefix="/auth", tags=["auth"])

MFA_PENDING_KEY = "pending_mfa"
MFA_PENDING_TTL = 300  # seconds a password check stays valid before the 2FA step
# Fehlversuche zählen je Konto in der Datenbank. Ein Zähler im Sitzungs-Cookie
# ließe sich durch Wiedereinspielen des alten Cookies zurücksetzen.
MFA_LOCK_AFTER = 5
MFA_LOCK_MINUTES = 30
# Prüfen und Zählen laufen nacheinander, sonst unterlaufen gleichzeitige
# Anfragen die Sperre. Passt zum Betrieb mit genau einem Uvicorn-Worker.
_MFA_GUARD = threading.Lock()
WEBAUTHN_AUTH_KEY = "webauthn_auth"
WEBAUTHN_TTL = 300


def _user_out(db: Session, user: User) -> UserOut:
    return self_out(db, user)


def _mfa_methods(db: Session, user: User) -> list[str]:
    methods = ["totp"]
    if backup_codes_remaining(db, user) > 0:
        methods.append("backup_code")
    return methods


def _mfa_locked(until: datetime, now: datetime) -> HTTPException:
    seconds = max(1, int((until - now).total_seconds()))
    minutes = max(1, -(-seconds // 60))
    return HTTPException(
        status_code=429,
        detail=f"Zu viele falsche Codes. Bitte in {minutes} Minuten erneut anmelden.",
        headers={"Retry-After": str(seconds)},
    )


@router.post("/login", response_model=None)
def login(payload: LoginIn, request: Request, db: Session = Depends(get_db)) -> UserOut | MfaRequiredOut:
    key = client_key(request, "login")
    check(key, LOGIN_MAX, LOGIN_WINDOW)
    user = authenticate(db, payload.username.strip(), payload.password)
    if not user:
        record(key, LOGIN_WINDOW)
        raise HTTPException(status_code=401, detail="Anmeldung fehlgeschlagen")
    if not user.web_login:
        raise HTTPException(status_code=403, detail="Anmeldung nur am Terminal. Bitte Transponder verwenden.")
    clear(key)
    if user.totp_enabled and user.totp_secret:
        request.session.clear()
        request.session[MFA_PENDING_KEY] = {
            "uid": user.id,
            "exp": int(now_utc().timestamp()) + MFA_PENDING_TTL,
        }
        return MfaRequiredOut(methods=_mfa_methods(db, user))
    request.session.clear()
    write_session(request, user)
    db.add(AuditEvent(actor_id=user.id, action="login", entity_type="user", entity_id=str(user.id)))
    db.commit()
    return _user_out(db, user)


@router.post("/mfa", response_model=None)
def mfa(payload: MfaVerifyIn, request: Request, db: Session = Depends(get_db)) -> UserOut:
    key = client_key(request, "mfa")
    check(key, MFA_MAX, MFA_WINDOW)
    pending = request.session.get(MFA_PENDING_KEY)
    if not isinstance(pending, dict) or not pending.get("uid"):
        raise HTTPException(status_code=401, detail="Keine Anmeldung ausstehend. Bitte neu anmelden.")
    if int(pending.get("exp") or 0) < int(now_utc().timestamp()):
        request.session.clear()
        raise HTTPException(status_code=401, detail="Anmeldung abgelaufen. Bitte neu anmelden.")
    with _MFA_GUARD:
        user = db.get(User, int(pending["uid"]))
        if not user or not user.active or not user.web_login or not user.totp_enabled:
            request.session.clear()
            raise HTTPException(status_code=401, detail="Anmeldung fehlgeschlagen")
        now = now_utc()
        locked_until = user.mfa_locked_until
        if locked_until is not None and locked_until.tzinfo is None:
            locked_until = locked_until.replace(tzinfo=timezone.utc)
        if locked_until is not None and locked_until > now:
            request.session.clear()
            raise _mfa_locked(locked_until, now)

        step = matching_step(user.totp_secret, payload.code, user.totp_last_step)
        used_backup = False
        if step is None:
            used_backup = consume_backup_code(db, user, payload.code)
        if step is None and not used_backup:
            record(key, MFA_WINDOW)
            user.mfa_failed_count = int(user.mfa_failed_count or 0) + 1
            if user.mfa_failed_count >= MFA_LOCK_AFTER:
                user.mfa_failed_count = 0
                until = now + timedelta(minutes=MFA_LOCK_MINUTES)
                user.mfa_locked_until = until
                db.add(
                    AuditEvent(
                        actor_id=None,
                        action="login.mfa_locked",
                        entity_type="user",
                        entity_id=str(user.id),
                    )
                )
                db.commit()
                request.session.clear()
                raise _mfa_locked(until, now)
            db.commit()
            raise HTTPException(status_code=401, detail="Code ungültig")
        if step is not None:
            user.totp_last_step = step
        user.mfa_failed_count = 0
        user.mfa_locked_until = None
        db.commit()

    clear(key)
    request.session.clear()
    write_session(request, user)
    db.add(
        AuditEvent(
            actor_id=user.id,
            action="login",
            entity_type="user",
            entity_id=str(user.id),
            payload=json.dumps({"mfa": "backup_code" if used_backup else "totp"}),
        )
    )
    db.commit()
    return _user_out(db, user)


@router.post("/passkey/options", response_model=None)
def passkey_options(payload: PasskeyAuthOptionsIn, request: Request, db: Session = Depends(get_db)) -> dict:
    attempt(client_key(request, "passkey-options"), PASSKEY_OPTIONS_MAX, PASSKEY_OPTIONS_WINDOW)
    creds: list[WebAuthnCredential] = []
    if payload.username:
        key = normalize_username(payload.username)
        user = db.scalar(select(User).where(func.lower(User.username) == key))
        if user and user.active and user.web_login:
            creds = list(db.scalars(select(WebAuthnCredential).where(WebAuthnCredential.user_id == user.id)))
    options, _ = authentication_options(request, creds)
    request.session[WEBAUTHN_AUTH_KEY] = {
        "challenge": bytes_to_base64url(options.challenge),
        "exp": int(now_utc().timestamp()) + WEBAUTHN_TTL,
    }
    return json.loads(options_to_json(options))


@router.post("/passkey/verify", response_model=None)
def passkey_verify(payload: PasskeyAuthVerifyIn, request: Request, db: Session = Depends(get_db)) -> UserOut:
    key = client_key(request, "passkey")
    check(key, PASSKEY_MAX, PASSKEY_WINDOW)
    pending = request.session.get(WEBAUTHN_AUTH_KEY)
    if not isinstance(pending, dict) or not pending.get("challenge"):
        raise HTTPException(status_code=401, detail="Keine Passkey-Anmeldung ausstehend.")
    if int(pending.get("exp") or 0) < int(now_utc().timestamp()):
        request.session.clear()
        raise HTTPException(status_code=401, detail="Anmeldung abgelaufen. Bitte neu versuchen.")
    raw_id = credential_raw_id(payload.credential)
    cred = db.scalar(select(WebAuthnCredential).where(WebAuthnCredential.credential_id == raw_id)) if raw_id else None
    if not cred:
        record(key, PASSKEY_WINDOW)
        raise HTTPException(status_code=401, detail="Passkey unbekannt")
    user = db.get(User, cred.user_id)
    if not user or not user.active or not user.web_login:
        record(key, PASSKEY_WINDOW)
        raise HTTPException(status_code=403, detail="Anmeldung nicht möglich")
    try:
        new_count = verify_authentication(request, payload.credential, pending["challenge"], cred)
    except Exception:
        record(key, PASSKEY_WINDOW)
        raise HTTPException(status_code=401, detail="Passkey-Anmeldung fehlgeschlagen")
    cred.sign_count = new_count
    cred.last_used_at = now_utc()
    clear(key)
    request.session.clear()
    write_session(request, user)
    db.add(
        AuditEvent(
            actor_id=user.id,
            action="login",
            entity_type="user",
            entity_id=str(user.id),
            payload=json.dumps({"mfa": "passkey"}),
        )
    )
    db.commit()
    return _user_out(db, user)


@router.post("/logout")
def logout(request: Request):
    request.session.clear()
    return {"ok": True}


@router.get("/me", response_model=UserOut)
def me(request: Request, db: Session = Depends(get_db)):
    return _user_out(db, current_user(request, db, allow_password_change=True, allow_security_setup=True))


@router.post("/forgot")
def forgot(payload: ForgotIn, request: Request, db: Session = Depends(get_db)):
    attempt(client_key(request, "forgot"), FORGOT_MAX, FORGOT_WINDOW)
    user = find_local_user(db, payload.username_or_email)
    if (
        user
        and user.active
        and user.web_login
        and user.auth_source == "local"
        and user.email
    ):
        if not recent_unused_token(db, user, "reset", timedelta(minutes=RESET_RESEND_MINUTES)):
            try:
                send_access_mail(db, user, purpose="reset")
                db.add(
                    AuditEvent(
                        actor_id=None,
                        action="password.forgot",
                        entity_type="user",
                        entity_id=str(user.id),
                    )
                )
                db.commit()
            except Exception:
                db.rollback()
    return {"ok": True}


@router.get("/password-token", response_model=ResetInfoOut)
def password_token_info(token: str, request: Request, db: Session = Depends(get_db)):
    attempt(client_key(request, "password-token"), TOKEN_MAX, TOKEN_WINDOW)
    row = lookup_mail_token(db, token)
    if not row:
        raise HTTPException(400, "Link ist ungültig oder abgelaufen")
    user = db.get(User, row.user_id)
    if not user or not user.active:
        raise HTTPException(400, "Link ist ungültig oder abgelaufen")
    return ResetInfoOut(username=user.username, display_name=user.display_name, purpose=row.purpose)


@router.post("/password-token")
def consume_password_token(payload: ResetIn, request: Request, db: Session = Depends(get_db)):
    from app.auth import now_utc

    key = client_key(request, "password-token")
    check(key, TOKEN_MAX, TOKEN_WINDOW)
    row = lookup_mail_token(db, payload.token)
    if not row:
        record(key, TOKEN_WINDOW)
        raise HTTPException(400, "Link ist ungültig oder abgelaufen")
    user = db.get(User, row.user_id)
    if not user or not user.active or user.auth_source != "local":
        record(key, TOKEN_WINDOW)
        raise HTTPException(400, "Link ist ungültig oder abgelaufen")
    if not user.web_login:
        raise HTTPException(400, "Keine Web-Anmeldung für diesen Benutzer")
    clear(key)
    user.password_hash = hash_password(payload.password)
    user.must_change_password = False
    row.used_at = now_utc()
    bump_session_rev(user)
    db.add(
        AuditEvent(
            actor_id=user.id,
            action="password.reset" if row.purpose == "reset" else "password.invite",
            entity_type="user",
            entity_id=str(user.id),
        )
    )
    db.commit()
    request.session.clear()
    return {"ok": True}
