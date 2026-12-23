from __future__ import annotations

import hmac
import secrets
import time

import pyotp
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import TotpBackupCode, User
from app.security import hash_password, verify_password

BACKUP_CODE_COUNT = 10
_CODE_ALPHABET = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"  # no ambiguous chars (0/O, 1/I)


def new_secret() -> str:
    """A fresh base32 TOTP secret compatible with common authenticator apps."""
    return pyotp.random_base32()


def provisioning_uri(secret: str, username: str, issuer: str) -> str:
    return pyotp.TOTP(secret).provisioning_uri(name=username, issuer_name=issuer)


def matching_step(secret: str | None, code: str, after_step: int | None = None) -> int | None:
    """Zeitschritt, zu dem der Code passt, sonst None.

    Geprüft werden der aktuelle Schritt und je einer davor und danach (±30 s
    Uhrenabweichung). Mit after_step zählen nur spätere Schritte: So gilt ein
    bei der Anmeldung schon benutzter Code kein zweites Mal.
    """
    if not secret or not code:
        return None
    cleaned = code.strip().replace(" ", "")
    if not (cleaned.isascii() and cleaned.isdigit()):
        return None
    totp = pyotp.TOTP(secret)
    current = int(time.time()) // totp.interval
    for step in (current, current - 1, current + 1):
        if after_step is not None and step <= after_step:
            continue
        if hmac.compare_digest(totp.generate_otp(step), cleaned):
            return step
    return None


def verify_code(secret: str | None, code: str) -> bool:
    return matching_step(secret, code) is not None


def qr_svg_data_uri(uri: str) -> str:
    """Base64 SVG data URI for the otpauth URI (renders reliably in <img src>)."""
    import base64
    import io

    import segno

    qr = segno.make(uri, error="m")
    buf = io.BytesIO()
    qr.save(buf, kind="svg", scale=5, border=2)
    b64 = base64.b64encode(buf.getvalue()).decode("ascii")
    return "data:image/svg+xml;base64," + b64


def _normalize_backup(code: str) -> str:
    return code.strip().upper().replace("-", "").replace(" ", "")


def generate_backup_codes(db: Session, user: User) -> list[str]:
    """Replace any existing backup codes with a fresh batch; return the plaintext once."""
    for row in db.scalars(select(TotpBackupCode).where(TotpBackupCode.user_id == user.id)):
        db.delete(row)
    codes: list[str] = []
    for _ in range(BACKUP_CODE_COUNT):
        raw = "".join(secrets.choice(_CODE_ALPHABET) for _ in range(10))
        codes.append(f"{raw[:5]}-{raw[5:]}")
        db.add(TotpBackupCode(user_id=user.id, code_hash=hash_password(raw)))
    return codes


def consume_backup_code(db: Session, user: User, code: str) -> bool:
    raw = _normalize_backup(code)
    # Backup-Codes haben zehn Zeichen. Alles andere muss nicht gegen jeden Hash laufen.
    if len(raw) != 10:
        return False
    for row in db.scalars(
        select(TotpBackupCode).where(TotpBackupCode.user_id == user.id, TotpBackupCode.used_at.is_(None))
    ):
        if verify_password(raw, row.code_hash):
            from app.auth import now_utc

            row.used_at = now_utc()
            return True
    return False


def backup_codes_remaining(db: Session, user: User) -> int:
    return int(
        db.query(TotpBackupCode)
        .filter(TotpBackupCode.user_id == user.id, TotpBackupCode.used_at.is_(None))
        .count()
    )


def clear_totp(db: Session, user: User) -> None:
    for row in db.scalars(select(TotpBackupCode).where(TotpBackupCode.user_id == user.id)):
        db.delete(row)
    user.totp_secret = None
    user.totp_enabled = False
    user.totp_confirmed_at = None
    user.totp_last_step = None
