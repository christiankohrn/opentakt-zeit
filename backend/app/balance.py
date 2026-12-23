from __future__ import annotations

from datetime import date, timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app.auth import as_local, now_utc
from app.holidays import calendar_map
from app.models import Absence, DayModel, Punch, User, WorkModel
from app.timecalc import PunchIndex, punches_window_for_month, summarize_day
from app.workmodels import load_frozen_map, load_timeline, model_for, overlay_model


def hired_on(user: User) -> date:
    if user.hired_on:
        return user.hired_on
    if user.created_at:
        return as_local(user.created_at).date()
    return date(2000, 1, 1)


def is_employed(user: User, day: date) -> bool:
    if day < hired_on(user):
        return False
    if user.left_on is not None and day > user.left_on:
        return False
    return True


def employment_end(user: User, today: date) -> date:
    if user.left_on is not None and user.left_on < today:
        return user.left_on
    return today


def resolve_model(user: User, day: date, timeline, frozen: dict | None = None, model_override=None):
    """Arbeitsmodell für den Tag: Tagesmodell, Verlauf, Standard, eingefrorene Regeln."""
    if not is_employed(user, day):
        return None
    model = model_override if model_override is not None else model_for(timeline, day, user.work_model)
    if model is not None and frozen:
        fields = frozen.get(str(model.id))
        if isinstance(fields, dict):
            model = overlay_model(model, fields)
    return model


def summarize_user_day(
    user: User,
    punches,
    day: date,
    timeline,
    absence=None,
    calendar=None,
    frozen: dict | None = None,
    model_override: WorkModel | None = None,
) -> dict:
    employed = is_employed(user, day)
    model = resolve_model(user, day, timeline, frozen, model_override)
    summary = summarize_day(
        punches,
        day,
        model,
        absence=absence,
        auto_break=bool(user.auto_break),
        calendar=calendar,
    )
    summary["model_id"] = model.id if model is not None else None
    summary["model_name"] = model.name if model is not None else None
    summary["day_model"] = model_override is not None
    if not employed:
        summary["soll_hours"] = 0.0
        summary["delta_hours"] = 0.0
        summary["warnings"] = [w for w in summary["warnings"] if w != "missing_day"]
    return summary


def _flex_sum(days: list[dict], month: str | None = None) -> float:
    total = 0.0
    for d in days:
        if month and not str(d.get("date", "")).startswith(month):
            continue
        total += float(d.get("delta_hours") or 0)
    return total


def load_day_models(db: Session, user_id: int, start: date, last: date) -> dict[date, WorkModel]:
    rows = db.scalars(
        select(DayModel)
        .options(selectinload(DayModel.work_model))
        .where(DayModel.user_id == user_id, DayModel.day >= start, DayModel.day <= last)
    )
    return {row.day: row.work_model for row in rows}


def load_day_model_map(db: Session, user_ids: list[int], start: date, last: date) -> dict[tuple[int, date], WorkModel]:
    if not user_ids:
        return {}
    rows = db.scalars(
        select(DayModel)
        .options(selectinload(DayModel.work_model))
        .where(DayModel.user_id.in_(user_ids), DayModel.day >= start, DayModel.day <= last)
    )
    return {(row.user_id, row.day): row.work_model for row in rows}


def days_in_range(db: Session, user: User, start: date, last: date) -> list[dict]:
    if last < start:
        return []
    end = last + timedelta(days=1)
    q_start, q_end = punches_window_for_month(start, last)
    punches = PunchIndex(
        db.scalars(
            select(Punch)
            .where(Punch.user_id == user.id, Punch.server_time >= q_start, Punch.server_time < q_end)
            .order_by(Punch.server_time)
        )
    )
    absences = {
        a.day: a
        for a in db.scalars(select(Absence).where(Absence.user_id == user.id, Absence.day >= start, Absence.day <= last))
    }
    timeline = load_timeline(db, user.id)
    cal = calendar_map(db, start, last)
    frozen = load_frozen_map(db, [user.id])
    day_models = load_day_models(db, user.id, start, last)
    days = []
    cur = start
    while cur < end:
        days.append(
            summarize_user_day(
                user,
                punches,
                cur,
                timeline,
                absence=absences.get(cur),
                calendar=cal.get(cur),
                frozen=frozen.get((user.id, cur.year, cur.month)),
                model_override=day_models.get(cur),
            )
        )
        cur += timedelta(days=1)
    return days


def month_days(db: Session, user: User, year: int, month: int) -> list[dict]:
    start = date(year, month, 1)
    end = date(year + 1, 1, 1) if month == 12 else date(year, month + 1, 1)
    last = end - timedelta(days=1)
    return days_in_range(db, user, start, last)


def _with_model(db: Session, user: User) -> User:
    if user.work_model is not None:
        return user
    return db.scalar(select(User).options(selectinload(User.work_model)).where(User.id == user.id)) or user


def month_flex_hours(db: Session, user: User, when=None, month: str | None = None) -> float:
    from app.closings import month_delta

    today = as_local(when or now_utc()).date()
    if month:
        year, mon = (int(part) for part in month.split("-"))
    else:
        year, mon = today.year, today.month
    return month_delta(db, _with_model(db, user), year, mon, today)


def account_hours(db: Session, user: User, when=None, month: str | None = None) -> tuple[float, float]:
    from app.closings import flex_as_of

    user = _with_model(db, user)
    last = employment_end(user, as_local(when or now_utc()).date())
    return month_flex_hours(db, user, when, month), flex_as_of(db, user, last)


def own_account_hours(
    db: Session, user: User, when=None, month: str | None = None
) -> tuple[float, float | None]:
    """Monat und Gesamtsaldo, wie die Person selbst sie sieht. Ohne Stichtag kein Gesamtsaldo."""
    from app.closings import total_known

    if total_known(db, user):
        return account_hours(db, user, when, month)
    return month_flex_hours(db, user, when, month), None


def format_hm(hours: float, signed: bool = False) -> str:
    minutes = int(round(float(hours) * 60))
    sign = ""
    if minutes < 0:
        sign = "-"
        minutes = -minutes
    elif signed and minutes > 0:
        sign = "+"
    whole, mins = divmod(minutes, 60)
    return f"{sign}{whole}:{mins:02d}"


def format_flex(hours: float) -> str:
    return format_hm(hours, signed=True)
