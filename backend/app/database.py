from __future__ import annotations

from collections.abc import Generator
from pathlib import Path

from sqlalchemy import create_engine, event, inspect, select, text
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker

from app.config import get_config


class Base(DeclarativeBase):
    pass


def _sqlite_url(path: str) -> str:
    p = Path(path)
    try:
        p.parent.mkdir(parents=True, exist_ok=True)
    except OSError:
        p = Path(__file__).resolve().parents[2] / "data" / "app.db"
        p.parent.mkdir(parents=True, exist_ok=True)
    return f"sqlite:///{p.as_posix()}"


def make_engine():
    cfg = get_config()
    engine = create_engine(
        _sqlite_url(cfg.database_path),
        echo=False,
        future=True,
        connect_args={"check_same_thread": False},
    )

    @event.listens_for(engine, "connect")
    def _on_connect(dbapi_conn, _connection_record):  # noqa: ANN001
        cur = dbapi_conn.cursor()
        cur.execute("PRAGMA foreign_keys=ON")
        cur.execute("PRAGMA journal_mode=WAL")
        cur.execute("PRAGMA busy_timeout=5000")
        cur.close()

    return engine


engine = make_engine()
SessionLocal = sessionmaker(bind=engine, autoflush=False, autocommit=False, future=True)


def ensure_schema() -> None:
    from app.models import Base as ModelBase, User
    from app.workmodels import ensure_initial_assignment

    ModelBase.metadata.create_all(bind=engine)
    cols = {c["name"] for c in inspect(engine).get_columns("users")}
    alters: list[str] = []
    if "first_name" not in cols:
        alters.append("ALTER TABLE users ADD COLUMN first_name VARCHAR(80) NOT NULL DEFAULT ''")
    if "last_name" not in cols:
        alters.append("ALTER TABLE users ADD COLUMN last_name VARCHAR(120) NOT NULL DEFAULT ''")
    if "auto_break" not in cols:
        alters.append("ALTER TABLE users ADD COLUMN auto_break BOOLEAN NOT NULL DEFAULT 1")
    if "transponder_id" not in cols:
        alters.append("ALTER TABLE users ADD COLUMN transponder_id VARCHAR(80)")
    if "web_login" not in cols:
        alters.append("ALTER TABLE users ADD COLUMN web_login BOOLEAN NOT NULL DEFAULT 1")
    if "session_rev" not in cols:
        alters.append("ALTER TABLE users ADD COLUMN session_rev INTEGER NOT NULL DEFAULT 0")
    if "must_change_password" not in cols:
        alters.append("ALTER TABLE users ADD COLUMN must_change_password BOOLEAN NOT NULL DEFAULT 0")
    if "hired_on" not in cols:
        alters.append("ALTER TABLE users ADD COLUMN hired_on DATE")
    if "left_on" not in cols:
        alters.append("ALTER TABLE users ADD COLUMN left_on DATE")
    if "birthday" not in cols:
        alters.append("ALTER TABLE users ADD COLUMN birthday DATE")
    if "vacation_days_year" not in cols:
        alters.append("ALTER TABLE users ADD COLUMN vacation_days_year FLOAT")
    if "opening_balance_hours" not in cols:
        alters.append("ALTER TABLE users ADD COLUMN opening_balance_hours FLOAT NOT NULL DEFAULT 0")
    if "opening_balance_on" not in cols:
        alters.append("ALTER TABLE users ADD COLUMN opening_balance_on DATE")
    if "flex_cap_hours" not in cols:
        alters.append("ALTER TABLE users ADD COLUMN flex_cap_hours FLOAT")
    if "skip_flex_on_close" not in cols:
        alters.append("ALTER TABLE users ADD COLUMN skip_flex_on_close BOOLEAN NOT NULL DEFAULT 0")
    if "journal_by_mail" not in cols:
        alters.append("ALTER TABLE users ADD COLUMN journal_by_mail BOOLEAN NOT NULL DEFAULT 0")
    if "department_id" not in cols:
        alters.append("ALTER TABLE users ADD COLUMN department_id INTEGER")
    if "totp_secret" not in cols:
        alters.append("ALTER TABLE users ADD COLUMN totp_secret VARCHAR(64)")
    if "totp_enabled" not in cols:
        alters.append("ALTER TABLE users ADD COLUMN totp_enabled BOOLEAN NOT NULL DEFAULT 0")
    if "totp_confirmed_at" not in cols:
        alters.append("ALTER TABLE users ADD COLUMN totp_confirmed_at DATETIME")
    if "totp_last_step" not in cols:
        alters.append("ALTER TABLE users ADD COLUMN totp_last_step INTEGER")
    if "mfa_failed_count" not in cols:
        alters.append("ALTER TABLE users ADD COLUMN mfa_failed_count INTEGER NOT NULL DEFAULT 0")
    if "mfa_locked_until" not in cols:
        alters.append("ALTER TABLE users ADD COLUMN mfa_locked_until DATETIME")
    org_cols = {c["name"] for c in inspect(engine).get_columns("org_settings")} if inspect(engine).has_table("org_settings") else set()
    if "ledger_from" not in org_cols:
        alters.append("ALTER TABLE org_settings ADD COLUMN ledger_from DATE")
    if "smtp_configured" not in org_cols:
        alters.append("ALTER TABLE org_settings ADD COLUMN smtp_configured BOOLEAN NOT NULL DEFAULT 0")
    if "smtp_enabled" not in org_cols:
        alters.append("ALTER TABLE org_settings ADD COLUMN smtp_enabled BOOLEAN NOT NULL DEFAULT 0")
    if "smtp_host" not in org_cols:
        alters.append("ALTER TABLE org_settings ADD COLUMN smtp_host VARCHAR(200) NOT NULL DEFAULT ''")
    if "smtp_port" not in org_cols:
        alters.append("ALTER TABLE org_settings ADD COLUMN smtp_port INTEGER NOT NULL DEFAULT 587")
    if "smtp_username" not in org_cols:
        alters.append("ALTER TABLE org_settings ADD COLUMN smtp_username VARCHAR(200) NOT NULL DEFAULT ''")
    if "smtp_password" not in org_cols:
        alters.append("ALTER TABLE org_settings ADD COLUMN smtp_password VARCHAR(400) NOT NULL DEFAULT ''")
    if "smtp_from" not in org_cols:
        alters.append("ALTER TABLE org_settings ADD COLUMN smtp_from VARCHAR(200) NOT NULL DEFAULT ''")
    if "smtp_use_tls" not in org_cols:
        alters.append("ALTER TABLE org_settings ADD COLUMN smtp_use_tls BOOLEAN NOT NULL DEFAULT 1")
    if "smtp_use_ssl" not in org_cols:
        alters.append("ALTER TABLE org_settings ADD COLUMN smtp_use_ssl BOOLEAN NOT NULL DEFAULT 0")
    for _role in ("employee", "supervisor", "hr", "admin"):
        if f"mfa_policy_{_role}" not in org_cols:
            alters.append(f"ALTER TABLE org_settings ADD COLUMN mfa_policy_{_role} VARCHAR(16) NOT NULL DEFAULT 'off'")
    if "dfcom_poll_enabled" not in org_cols:
        alters.append("ALTER TABLE org_settings ADD COLUMN dfcom_poll_enabled BOOLEAN NOT NULL DEFAULT 0")
    if "dfcom_poll_dry_run" not in org_cols:
        alters.append("ALTER TABLE org_settings ADD COLUMN dfcom_poll_dry_run BOOLEAN NOT NULL DEFAULT 1")
    if "dfcom_poll_interval_sec" not in org_cols:
        alters.append("ALTER TABLE org_settings ADD COLUMN dfcom_poll_interval_sec INTEGER NOT NULL DEFAULT 20")
    if "dfcom_sync_lists" not in org_cols:
        alters.append("ALTER TABLE org_settings ADD COLUMN dfcom_sync_lists BOOLEAN NOT NULL DEFAULT 1")
    if "dfcom_last_poll" not in org_cols:
        alters.append("ALTER TABLE org_settings ADD COLUMN dfcom_last_poll TEXT")
    if "esp_ok_line1" not in org_cols:
        alters.append("ALTER TABLE org_settings ADD COLUMN esp_ok_line1 VARCHAR(80) NOT NULL DEFAULT '{first_name}'")
    if "esp_ok_line2" not in org_cols:
        alters.append("ALTER TABLE org_settings ADD COLUMN esp_ok_line2 VARCHAR(80) NOT NULL DEFAULT '{kind} {flex_month}'")
    if "esp_terminal_secret" not in org_cols:
        alters.append("ALTER TABLE org_settings ADD COLUMN esp_terminal_secret VARCHAR(200) NOT NULL DEFAULT ''")
    if "import_token" not in org_cols:
        alters.append("ALTER TABLE org_settings ADD COLUMN import_token VARCHAR(200) NOT NULL DEFAULT ''")
    if "esp_firmware_version" not in org_cols:
        alters.append("ALTER TABLE org_settings ADD COLUMN esp_firmware_version INTEGER NOT NULL DEFAULT 0")
    punch_cols = {c["name"] for c in inspect(engine).get_columns("punches")} if inspect(engine).has_table("punches") else set()
    if "device_id" not in punch_cols:
        alters.append("ALTER TABLE punches ADD COLUMN device_id VARCHAR(80)")
    if "terminal_name" not in punch_cols:
        alters.append("ALTER TABLE punches ADD COLUMN terminal_name VARCHAR(120) NOT NULL DEFAULT ''")
    model_cols = (
        {c["name"] for c in inspect(engine).get_columns("work_models")}
        if inspect(engine).has_table("work_models")
        else set()
    )
    for column, ddl in (
        ("round_start_before", "INTEGER NOT NULL DEFAULT 0"),
        ("round_start_after", "INTEGER NOT NULL DEFAULT 0"),
        ("round_end_before", "INTEGER NOT NULL DEFAULT 0"),
        ("round_end_after", "INTEGER NOT NULL DEFAULT 0"),
        ("round_first_threshold", "INTEGER NOT NULL DEFAULT 0"),
        ("round_first_step", "INTEGER NOT NULL DEFAULT 0"),
        ("round_last_threshold", "INTEGER NOT NULL DEFAULT 0"),
        ("round_last_step", "INTEGER NOT NULL DEFAULT 0"),
        ("booking_corridor", "TEXT NOT NULL DEFAULT ''"),
        ("shifts", "TEXT NOT NULL DEFAULT ''"),
        ("break_rules", "TEXT NOT NULL DEFAULT ''"),
        ("break_mode", "VARCHAR(16) NOT NULL DEFAULT 'threshold'"),
        ("fixed_breaks", "TEXT NOT NULL DEFAULT ''"),
    ):
        if column not in model_cols:
            alters.append(f"ALTER TABLE work_models ADD COLUMN {column} {ddl}")
    closing_cols = (
        {c["name"] for c in inspect(engine).get_columns("month_closings")}
        if inspect(engine).has_table("month_closings")
        else set()
    )
    if "rules_json" not in closing_cols:
        alters.append("ALTER TABLE month_closings ADD COLUMN rules_json TEXT")
    term_cols = (
        {c["name"] for c in inspect(engine).get_columns("terminal_devices")}
        if inspect(engine).has_table("terminal_devices")
        else set()
    )
    if "last_list_hash" not in term_cols:
        alters.append("ALTER TABLE terminal_devices ADD COLUMN last_list_hash VARCHAR(64) NOT NULL DEFAULT ''")
    if alters:
        with engine.begin() as conn:
            for stmt in alters:
                conn.execute(text(stmt))
    with engine.begin() as conn:
        conn.execute(text("CREATE UNIQUE INDEX IF NOT EXISTS ix_users_transponder_id ON users (transponder_id)"))
        conn.execute(text("UPDATE users SET hired_on = date(created_at) WHERE hired_on IS NULL"))
    db = SessionLocal()
    try:
        for user in db.scalars(select(User)):
            ensure_initial_assignment(db, user)
        from app.models import OrgSettings
        from app.config import get_config

        if db.get(OrgSettings, 1) is None:
            db.add(OrgSettings(id=1, bundesland=(get_config().bundesland or "NW").upper()))
        db.commit()
    finally:
        db.close()
    _restrict_db_permissions()


def _restrict_db_permissions() -> None:
    """Datenbankdateien nur für den Besitzer lesbar machen (Secrets!)."""
    try:
        base = Path(get_config().database_path)
    except Exception:
        return
    for suffix in ("", "-wal", "-shm", "-journal"):
        try:
            candidate = base if not suffix else base.parent / (base.name + suffix)
            if candidate.is_file():
                candidate.chmod(0o600)
        except OSError:
            continue


def get_db() -> Generator[Session, None, None]:
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
