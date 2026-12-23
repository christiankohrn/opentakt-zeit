from __future__ import annotations

from datetime import date, datetime, time, timezone
from typing import Optional

from sqlalchemy import Date, DateTime, Float, ForeignKey, Integer, String, Text, Time, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database import Base


def utc_now() -> datetime:
    return datetime.now(timezone.utc)


class Department(Base):
    __tablename__ = "departments"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    name: Mapped[str] = mapped_column(String(120), unique=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)

    users: Mapped[list["User"]] = relationship(back_populates="department")


class WorkModel(Base):
    __tablename__ = "work_models"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    name: Mapped[str] = mapped_column(String(120))
    kind: Mapped[str] = mapped_column(String(32), default="flextime")
    hours_mon: Mapped[float] = mapped_column(Float, default=8.0)
    hours_tue: Mapped[float] = mapped_column(Float, default=8.0)
    hours_wed: Mapped[float] = mapped_column(Float, default=8.0)
    hours_thu: Mapped[float] = mapped_column(Float, default=8.0)
    hours_fri: Mapped[float] = mapped_column(Float, default=8.0)
    hours_sat: Mapped[float] = mapped_column(Float, default=0.0)
    hours_sun: Mapped[float] = mapped_column(Float, default=0.0)
    round_start_before: Mapped[int] = mapped_column(Integer, default=0)
    round_start_after: Mapped[int] = mapped_column(Integer, default=0)
    round_end_before: Mapped[int] = mapped_column(Integer, default=0)
    round_end_after: Mapped[int] = mapped_column(Integer, default=0)
    round_first_threshold: Mapped[int] = mapped_column(Integer, default=0)
    round_first_step: Mapped[int] = mapped_column(Integer, default=0)
    round_last_threshold: Mapped[int] = mapped_column(Integer, default=0)
    round_last_step: Mapped[int] = mapped_column(Integer, default=0)
    booking_corridor: Mapped[str] = mapped_column(Text, default="")
    shifts: Mapped[str] = mapped_column(Text, default="")
    break_rules: Mapped[str] = mapped_column(Text, default="")
    break_mode: Mapped[str] = mapped_column(String(16), default="threshold")
    fixed_breaks: Mapped[str] = mapped_column(Text, default="")
    core_start: Mapped[Optional[time]] = mapped_column(Time, nullable=True)
    core_end: Mapped[Optional[time]] = mapped_column(Time, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)

    users: Mapped[list["User"]] = relationship(back_populates="work_model")
    assignments: Mapped[list["WorkModelAssignment"]] = relationship(back_populates="work_model")


class User(Base):
    __tablename__ = "users"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    username: Mapped[str] = mapped_column(String(80), unique=True, index=True)
    first_name: Mapped[str] = mapped_column(String(80), default="")
    last_name: Mapped[str] = mapped_column(String(120), default="")
    display_name: Mapped[str] = mapped_column(String(160))
    email: Mapped[Optional[str]] = mapped_column(String(200), nullable=True)
    password_hash: Mapped[Optional[str]] = mapped_column(String(200), nullable=True)
    auth_source: Mapped[str] = mapped_column(String(16), default="local")
    role: Mapped[str] = mapped_column(String(32), default="employee")
    active: Mapped[bool] = mapped_column(default=True)
    work_model_id: Mapped[Optional[int]] = mapped_column(ForeignKey("work_models.id"), nullable=True)
    department_id: Mapped[Optional[int]] = mapped_column(ForeignKey("departments.id"), nullable=True)
    auto_break: Mapped[bool] = mapped_column(default=True)
    transponder_id: Mapped[Optional[str]] = mapped_column(String(80), unique=True, nullable=True)
    web_login: Mapped[bool] = mapped_column(default=True)
    hired_on: Mapped[Optional[date]] = mapped_column(Date, nullable=True)
    left_on: Mapped[Optional[date]] = mapped_column(Date, nullable=True)
    birthday: Mapped[Optional[date]] = mapped_column(Date, nullable=True)
    vacation_days_year: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    opening_balance_hours: Mapped[float] = mapped_column(Float, default=0.0)
    opening_balance_on: Mapped[Optional[date]] = mapped_column(Date, nullable=True)
    flex_cap_hours: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    skip_flex_on_close: Mapped[bool] = mapped_column(default=False)
    journal_by_mail: Mapped[bool] = mapped_column(default=False)
    session_rev: Mapped[int] = mapped_column(Integer, default=0)
    must_change_password: Mapped[bool] = mapped_column(default=False)
    totp_secret: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)
    totp_enabled: Mapped[bool] = mapped_column(default=False)
    totp_confirmed_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    # Zeitschritt des zuletzt bei der Anmeldung angenommenen Codes; derselbe Code gilt kein zweites Mal.
    totp_last_step: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    mfa_failed_count: Mapped[int] = mapped_column(Integer, default=0)
    mfa_locked_until: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)

    work_model: Mapped[Optional[WorkModel]] = relationship(back_populates="users")
    department: Mapped[Optional[Department]] = relationship(back_populates="users")
    model_assignments: Mapped[list["WorkModelAssignment"]] = relationship(
        back_populates="user",
        foreign_keys="WorkModelAssignment.user_id",
    )
    punches: Mapped[list["Punch"]] = relationship(
        back_populates="user",
        foreign_keys="Punch.user_id",
    )


class WorkModelAssignment(Base):
    __tablename__ = "work_model_assignments"
    __table_args__ = (UniqueConstraint("user_id", "valid_from", name="uq_work_model_assignment_day"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    work_model_id: Mapped[int] = mapped_column(ForeignKey("work_models.id"), index=True)
    valid_from: Mapped[date] = mapped_column(Date, index=True)
    created_by_id: Mapped[int] = mapped_column(ForeignKey("users.id"))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)

    user: Mapped[User] = relationship(back_populates="model_assignments", foreign_keys=[user_id])
    work_model: Mapped[WorkModel] = relationship(back_populates="assignments")


class Punch(Base):
    __tablename__ = "punches"
    __table_args__ = (UniqueConstraint("user_id", "client_event_id", name="uq_punch_client_event"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    kind: Mapped[str] = mapped_column(String(16))  # in, out, break_start, break_end
    server_time: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True)
    device_time: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    source: Mapped[str] = mapped_column(String(16), default="pwa")
    client_event_id: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)
    device_id: Mapped[Optional[str]] = mapped_column(String(80), nullable=True)
    terminal_name: Mapped[str] = mapped_column(String(120), default="")
    note: Mapped[Optional[str]] = mapped_column(String(300), nullable=True)
    voided_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    voided_by_id: Mapped[Optional[int]] = mapped_column(ForeignKey("users.id"), nullable=True)
    void_reason: Mapped[Optional[str]] = mapped_column(String(300), nullable=True)
    replaces_id: Mapped[Optional[int]] = mapped_column(ForeignKey("punches.id"), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)

    user: Mapped[User] = relationship(back_populates="punches", foreign_keys=[user_id])


class MonthClosing(Base):
    __tablename__ = "month_closings"
    __table_args__ = (UniqueConstraint("user_id", "year", "month", name="uq_month_closing"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    year: Mapped[int] = mapped_column(Integer)
    month: Mapped[int] = mapped_column(Integer)
    flex_hours: Mapped[float] = mapped_column(Float, default=0.0)
    closed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)
    closed_by_id: Mapped[Optional[int]] = mapped_column(ForeignKey("users.id"), nullable=True)
    rules_json: Mapped[Optional[str]] = mapped_column(Text, nullable=True)


class Absence(Base):
    __tablename__ = "absences"
    __table_args__ = (UniqueConstraint("user_id", "day", name="uq_absence_day"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    day: Mapped[date] = mapped_column(Date, index=True)
    kind: Mapped[str] = mapped_column(String(32))  # vacation, sick, school, special_leave, comp_time, holiday, other
    note: Mapped[Optional[str]] = mapped_column(String(300), nullable=True)
    created_by_id: Mapped[int] = mapped_column(ForeignKey("users.id"))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)


class VacationRequest(Base):
    __tablename__ = "vacation_requests"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    start: Mapped[date] = mapped_column(Date)
    end: Mapped[date] = mapped_column(Date)
    note: Mapped[Optional[str]] = mapped_column(String(300), nullable=True)
    status: Mapped[str] = mapped_column(String(16), default="open", index=True)  # open, approved, rejected, withdrawn
    decided_by_id: Mapped[Optional[int]] = mapped_column(ForeignKey("users.id"), nullable=True)
    decided_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    decision_note: Mapped[Optional[str]] = mapped_column(String(300), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)


class AccountEntry(Base):
    __tablename__ = "account_entries"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    kind: Mapped[str] = mapped_column(String(16))  # time, vacation
    day: Mapped[date] = mapped_column(Date, index=True)
    amount: Mapped[float] = mapped_column(Float)  # hours for time, days for vacation
    reason: Mapped[str] = mapped_column(String(200))
    created_by_id: Mapped[int] = mapped_column(ForeignKey("users.id"))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)


class DayModel(Base):
    __tablename__ = "day_models"
    __table_args__ = (UniqueConstraint("user_id", "day", name="uq_day_model"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    day: Mapped[date] = mapped_column(Date, index=True)
    work_model_id: Mapped[int] = mapped_column(ForeignKey("work_models.id"), index=True)
    created_by_id: Mapped[int] = mapped_column(ForeignKey("users.id"))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)

    work_model: Mapped[WorkModel] = relationship()


class DayAcceptance(Base):
    __tablename__ = "day_acceptances"
    __table_args__ = (UniqueConstraint("user_id", "day", name="uq_day_acceptance"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    day: Mapped[date] = mapped_column(Date, index=True)
    reason: Mapped[str] = mapped_column(String(300))
    warnings: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    accepted_by_id: Mapped[int] = mapped_column(ForeignKey("users.id"))
    accepted_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)


class CalendarEntry(Base):
    __tablename__ = "calendar_days"
    __table_args__ = (UniqueConstraint("day", name="uq_calendar_day"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    day: Mapped[date] = mapped_column(Date, index=True)
    kind: Mapped[str] = mapped_column(String(32))  # holiday, company_off
    name: Mapped[str] = mapped_column(String(160))
    created_by_id: Mapped[int] = mapped_column(ForeignKey("users.id"))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)


class OrgSettings(Base):
    __tablename__ = "org_settings"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    bundesland: Mapped[str] = mapped_column(String(8), default="NW")
    ledger_from: Mapped[Optional[date]] = mapped_column(Date, nullable=True)
    smtp_configured: Mapped[bool] = mapped_column(default=False)
    smtp_enabled: Mapped[bool] = mapped_column(default=False)
    smtp_host: Mapped[str] = mapped_column(String(200), default="")
    smtp_port: Mapped[int] = mapped_column(Integer, default=587)
    smtp_username: Mapped[str] = mapped_column(String(200), default="")
    smtp_password: Mapped[str] = mapped_column(String(400), default="")
    smtp_from: Mapped[str] = mapped_column(String(200), default="")
    smtp_use_tls: Mapped[bool] = mapped_column(default=True)
    smtp_use_ssl: Mapped[bool] = mapped_column(default=False)
    # Erzwungene starke Anmeldung je Rolle: off | totp | passkey | any
    mfa_policy_employee: Mapped[str] = mapped_column(String(16), default="off")
    mfa_policy_supervisor: Mapped[str] = mapped_column(String(16), default="off")
    mfa_policy_hr: Mapped[str] = mapped_column(String(16), default="off")
    mfa_policy_admin: Mapped[str] = mapped_column(String(16), default="off")
    dfcom_poll_enabled: Mapped[bool] = mapped_column(default=False)
    dfcom_poll_dry_run: Mapped[bool] = mapped_column(default=True)
    dfcom_poll_interval_sec: Mapped[int] = mapped_column(Integer, default=20)
    dfcom_sync_lists: Mapped[bool] = mapped_column(default=True)
    dfcom_last_poll: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    esp_ok_line1: Mapped[str] = mapped_column(String(80), default="{first_name}")
    esp_ok_line2: Mapped[str] = mapped_column(String(80), default="{kind} {flex_month}")
    esp_terminal_secret: Mapped[str] = mapped_column(String(200), default="")
    esp_firmware_version: Mapped[int] = mapped_column(Integer, default=0)
    import_token: Mapped[str] = mapped_column(String(200), default="")


class EspTerminal(Base):
    __tablename__ = "esp_terminals"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    device_id: Mapped[str] = mapped_column(String(80), unique=True, index=True)
    name: Mapped[str] = mapped_column(String(120), default="")
    firmware: Mapped[int] = mapped_column(Integer, default=0)
    last_ssid: Mapped[str] = mapped_column(String(80), default="")
    last_ip: Mapped[str] = mapped_column(String(64), default="")
    last_seen_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    wifi_ssid: Mapped[str] = mapped_column(String(80), default="")
    wifi_pass: Mapped[str] = mapped_column(String(200), default="")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)


class TerminalDevice(Base):
    __tablename__ = "terminal_devices"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    name: Mapped[str] = mapped_column(String(120), default="Terminal")
    host: Mapped[str] = mapped_column(String(200))
    port: Mapped[int] = mapped_column(Integer, default=8000)
    device_address: Mapped[int] = mapped_column(Integer, default=255)
    enabled: Mapped[bool] = mapped_column(default=True)
    last_poll_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    last_ok_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    last_error: Mapped[str] = mapped_column(String(400), default="")
    last_summary: Mapped[str] = mapped_column(String(500), default="")
    last_list_hash: Mapped[str] = mapped_column(String(64), default="")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)


class MailToken(Base):
    __tablename__ = "mail_tokens"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    purpose: Mapped[str] = mapped_column(String(16), index=True)
    token_hash: Mapped[str] = mapped_column(String(64), unique=True, index=True)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True)
    used_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)

    user: Mapped[User] = relationship()


class TotpBackupCode(Base):
    __tablename__ = "totp_backup_codes"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    code_hash: Mapped[str] = mapped_column(String(200))
    used_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)

    user: Mapped[User] = relationship()


class WebAuthnCredential(Base):
    __tablename__ = "webauthn_credentials"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    credential_id: Mapped[str] = mapped_column(String(255), unique=True, index=True)
    public_key: Mapped[str] = mapped_column(Text)
    sign_count: Mapped[int] = mapped_column(Integer, default=0)
    transports: Mapped[Optional[str]] = mapped_column(String(120), nullable=True)
    name: Mapped[str] = mapped_column(String(120), default="Passkey")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)
    last_used_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)

    user: Mapped[User] = relationship()


class AuditEvent(Base):
    __tablename__ = "audit_events"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, index=True)
    actor_id: Mapped[Optional[int]] = mapped_column(ForeignKey("users.id"), nullable=True)
    action: Mapped[str] = mapped_column(String(64), index=True)
    entity_type: Mapped[str] = mapped_column(String(32))
    entity_id: Mapped[Optional[str]] = mapped_column(String(32), nullable=True)
    payload: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
