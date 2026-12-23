"""Monatsabschluss: gespeicherter Saldo, damit nicht jeder Aufruf bei Eintritt neu rechnet."""

from __future__ import annotations

from datetime import date, timedelta

from fastapi import HTTPException
from sqlalchemy import and_, func, or_, select
from sqlalchemy.orm import Session

from app.accounts import time_hours
from app.auth import now_utc
from app.balance import days_in_range, employment_end, hired_on, load_day_model_map, summarize_user_day
from app.holidays import calendar_map
from app.models import Absence, AccountEntry, MonthClosing, Punch, User
from app.timecalc import PunchIndex, punches_window_for_month

MONTH_NAMES = (
    "Januar",
    "Februar",
    "März",
    "April",
    "Mai",
    "Juni",
    "Juli",
    "August",
    "September",
    "Oktober",
    "November",
    "Dezember",
)


def month_end(year: int, month: int) -> date:
    if month == 12:
        return date(year, 12, 31)
    return date(year, month + 1, 1) - timedelta(days=1)


def next_month(year: int, month: int) -> tuple[int, int]:
    if month == 12:
        return year + 1, 1
    return year, month + 1


def month_label(year: int, month: int) -> str:
    return f"{MONTH_NAMES[month - 1]} {year}"


CAP_REASON_PREFIX = "Automatische Kappung"
VORTRAG_REASON_PREFIX = "Vortrag aus Kappung"


def cap_reason(cap: float, year: int, month: int) -> str:
    return f"{CAP_REASON_PREFIX} auf {cap:g} Stunden ({month_label(year, month)})"


def drop_cap_carryovers(db: Session, user: User) -> date | None:
    """Entfernt automatische Vorträge. Der früheste Tag, sonst None."""
    rows = list(
        db.scalars(
            select(AccountEntry).where(
                AccountEntry.user_id == user.id,
                AccountEntry.kind == "time",
                AccountEntry.reason.like(f"{VORTRAG_REASON_PREFIX}%"),
            )
        )
    )
    if not rows:
        return None
    earliest = min(row.day for row in rows)
    for row in rows:
        db.delete(row)
    db.flush()
    return earliest


def flex_cap(user: User) -> float | None:
    """Kappungsgrenze in Stunden oder None, wenn nicht gekappt wird."""
    cap = user.flex_cap_hours
    if cap is None:
        return None
    try:
        value = float(cap)
    except (TypeError, ValueError):
        return None
    if value < 0:
        return None
    return value


def opening_hours(user: User) -> float:
    return float(user.opening_balance_hours or 0)


def ledger_from(db: Session) -> date | None:
    from app.models import OrgSettings

    row = db.get(OrgSettings, 1)
    if row is None:
        return None
    return row.ledger_from


def calc_start(db: Session, user: User) -> date:
    """Erster Tag, der in den Saldo eingeht. Eintritt darf davor liegen."""
    personal = user.opening_balance_on or hired_on(user)
    floor = ledger_from(db)
    if floor is not None and personal < floor:
        return floor
    return personal


def total_known(db: Session, user: User) -> bool:
    """Ob der Gesamtsaldo einen gewollten Anfang hat: Stichtag oder eigener Startsaldo.

    Fehlt beides, zählt er ab dem Eintritt und damit auch Jahre, in denen noch
    niemand hier gestempelt hat.
    """
    return user.opening_balance_on is not None or ledger_from(db) is not None


def first_closable(db: Session, user: User) -> tuple[int, int]:
    day = calc_start(db, user)
    return day.year, day.month


def _delta(day: dict) -> float:
    return float(day.get("delta_hours") or 0)


def _walk(db: Session, user: User, last: date) -> tuple[float, dict[tuple[int, int], float]]:
    """Saldo am `last` und den Stand am Ende jedes Monats ab dem ersten abschließbaren Monat."""
    start = calc_start(db, user)
    running = opening_hours(user)
    if last < start:
        floor = start - timedelta(days=1)
        if last >= floor:
            return running, {}
        return 0.0, {}
    end = min(last, employment_end(user, last))
    by_day: dict[str, float] = {}
    if end >= start:
        for day in days_in_range(db, user, start, end):
            by_day[str(day["date"])] = _delta(day)
        for row in db.scalars(
            select(AccountEntry).where(
                AccountEntry.user_id == user.id,
                AccountEntry.kind == "time",
                AccountEntry.day >= start,
                AccountEntry.day <= end,
            )
        ):
            key = row.day.isoformat()
            by_day[key] = by_day.get(key, 0.0) + float(row.amount)
    snapshots: dict[tuple[int, int], float] = {}
    first = first_closable(db, user)
    year, month = first
    target = (last.year, last.month)
    while (year, month) <= target:
        end_day = month_end(year, month)
        cursor = date(year, month, 1)
        while cursor <= end_day:
            if cursor >= start:
                running += by_day.get(cursor.isoformat(), 0.0)
            cursor += timedelta(days=1)
        snapshots[(year, month)] = running
        if end_day >= last:
            break
        year, month = next_month(year, month)
    return running, snapshots


def flex_as_of(db: Session, user: User, last: date) -> float:
    start = calc_start(db, user)
    chosen = _latest_usable(db, user.id, last, start)
    if chosen is not None:
        base = float(chosen.flex_hours)
        calc_from = month_end(chosen.year, chosen.month) + timedelta(days=1)
    else:
        if last < start:
            floor = start - timedelta(days=1)
            return opening_hours(user) if last >= floor else 0.0
        base = opening_hours(user)
        calc_from = start
    if calc_from > last:
        return base
    end = min(last, employment_end(user, last))
    if end < calc_from:
        return base
    worked = sum(_delta(day) for day in days_in_range(db, user, calc_from, end))
    return base + worked + time_hours(db, user.id, calc_from, end)


def month_delta(db: Session, user: User, year: int, month: int, today: date) -> float:
    start = max(date(year, month, 1), calc_start(db, user))
    end = min(month_end(year, month), employment_end(user, today))
    if end < start:
        return 0.0
    worked = sum(_delta(day) for day in days_in_range(db, user, start, end))
    return worked + time_hours(db, user.id, start, end)


def _pick_usable(rows, last: date, start: date) -> MonthClosing | None:
    floor = start - timedelta(days=1)
    for row in rows:
        end = month_end(row.year, row.month)
        if floor <= end <= last:
            return row
    return None


def _latest_usable(db: Session, user_id: int, last: date, start: date) -> MonthClosing | None:
    rows = list(
        db.scalars(
            select(MonthClosing)
            .where(MonthClosing.user_id == user_id)
            .order_by(MonthClosing.year.desc(), MonthClosing.month.desc())
        )
    )
    return _pick_usable(rows, last, start)


def month_is_closed(db: Session, user_id: int, day: date) -> bool:
    return affected_closing(db, user_id, day) is not None


def affected_closing(db: Session, user_id: int, day: date) -> tuple[int, int] | None:
    row = db.scalar(
        select(MonthClosing)
        .where(
            MonthClosing.user_id == user_id,
            or_(
                MonthClosing.year > day.year,
                and_(MonthClosing.year == day.year, MonthClosing.month >= day.month),
            ),
        )
        .order_by(MonthClosing.year, MonthClosing.month)
    )
    if row is None:
        return None
    return row.year, row.month


def closed_detail(year: int, month: int) -> dict:
    label = month_label(year, month)
    return {
        "code": "closed_month",
        "months": [f"{year:04d}-{month:02d}"],
        "message": (
            f"{label} ist abgeschlossen. Die Änderung wird gespeichert und die Abschlüsse "
            "ab diesem Monat neu gerechnet."
        ),
    }


def require_open(db: Session, pairs: list[tuple[int, date]], confirm: bool) -> list[tuple[int, int, int]]:
    found: dict[int, tuple[int, int]] = {}
    for user_id, day in pairs:
        hit = affected_closing(db, user_id, day)
        if hit is None:
            continue
        previous = found.get(user_id)
        if previous is None or hit < previous:
            found[user_id] = hit
    if not found:
        return []
    if not confirm:
        year, month = min(found.values())
        raise HTTPException(status_code=409, detail=closed_detail(year, month))
    return [(user_id, year, month) for user_id, (year, month) in found.items()]


def users_for_day(db: Session, day: date) -> list[tuple[int, date]]:
    rows = db.scalars(
        select(MonthClosing.user_id)
        .where(
            or_(
                MonthClosing.year > day.year,
                and_(MonthClosing.year == day.year, MonthClosing.month >= day.month),
            )
        )
        .distinct()
    )
    return [(user_id, day) for user_id in rows]


def any_closing(db: Session) -> bool:
    return db.scalar(select(MonthClosing.id).limit(1)) is not None


def earliest_per_user(db: Session) -> list[tuple[int, int, int]]:
    rows = db.scalars(select(MonthClosing).order_by(MonthClosing.user_id, MonthClosing.year, MonthClosing.month))
    first: dict[int, tuple[int, int]] = {}
    for row in rows:
        if row.user_id not in first:
            first[row.user_id] = (row.year, row.month)
    return [(user_id, year, month) for user_id, (year, month) in first.items()]


def _store(
    db: Session,
    user: User,
    snapshots: dict[tuple[int, int], float],
    actor_id: int | None,
    start: tuple[int, int],
    create: bool,
    zero_flex: bool = False,
) -> int:
    written = 0
    now = now_utc()
    for (year, month), flex in snapshots.items():
        if zero_flex:
            flex = 0.0
        if (year, month) < start:
            continue
        row = db.scalar(
            select(MonthClosing).where(
                MonthClosing.user_id == user.id,
                MonthClosing.year == year,
                MonthClosing.month == month,
            )
        )
        if row is None:
            if not create:
                continue
            db.add(
                MonthClosing(
                    user_id=user.id,
                    year=year,
                    month=month,
                    flex_hours=flex,
                    closed_at=now,
                    closed_by_id=actor_id,
                )
            )
        else:
            row.flex_hours = flex
            row.closed_at = now
            row.closed_by_id = actor_id
        written += 1
    return written


def assert_past_month(year: int, month: int) -> None:
    if not 1 <= month <= 12:
        raise HTTPException(status_code=400, detail="Ungültiger Monat")
    if month_end(year, month) >= date.today():
        raise HTTPException(status_code=400, detail="Nur Monate, die schon vorbei sind")


def _apply_cap(
    db: Session,
    user: User,
    snapshots: dict[tuple[int, int], float],
    begin: tuple[int, int],
    cap: float,
    actor_id: int | None,
) -> bool:
    """Bucht je neu abgeschlossenem Monat über der Grenze eine negative Korrektur.

    Der Folgemonat startet mit dem gekappten Stand. Zurückholen geht über eine
    manuelle Buchung. Gibt True zurück, wenn Buchungen entstanden sind und der
    Aufrufer neu laufen muss, damit die gespeicherten Stände zum Konto passen.
    """
    author = actor_id if actor_id is not None else user.id
    created = False
    year, month = begin
    while (year, month) in snapshots:
        excess = snapshots[(year, month)] - cap
        cut = round(excess, 2) if excess >= 0.005 else 0.0
        if cut > 0:
            last_day = month_end(year, month)
            db.add(
                AccountEntry(
                    user_id=user.id,
                    kind="time",
                    day=last_day,
                    amount=-cut,
                    reason=cap_reason(cap, year, month),
                    created_by_id=author,
                )
            )
            created = True
        year, month = next_month(year, month)
    if created:
        db.flush()
    return created


def close_one(db: Session, user: User, year: int, month: int, actor_id: int | None) -> int:
    carried = drop_cap_carryovers(db, user)
    if carried is not None:
        recalculate_user_from(db, user, carried.year, carried.month, actor_id)
    first = first_closable(db, user)
    if first > (year, month):
        return 0
    latest = db.scalar(
        select(MonthClosing)
        .where(MonthClosing.user_id == user.id)
        .order_by(MonthClosing.year.desc(), MonthClosing.month.desc())
    )
    begin = first
    if latest is not None:
        previous = (latest.year, latest.month)
        if previous >= (year, month):
            return 0
        begin = next_month(*previous)
        if begin < first:
            begin = first
    _total, snapshots = _walk(db, user, month_end(year, month))
    skip = bool(user.skip_flex_on_close)
    cap = None if skip else flex_cap(user)
    if cap is not None and _apply_cap(db, user, snapshots, begin, cap, actor_id):
        _total, snapshots = _walk(db, user, month_end(year, month))
    return _store(db, user, snapshots, actor_id, begin, create=True, zero_flex=skip)


def close_through(
    db: Session,
    year: int,
    month: int,
    actor_id: int | None,
    on_user=None,
) -> int:
    assert_past_month(year, month)
    users = list(db.scalars(select(User).order_by(User.id)))
    written = 0
    total = len(users)
    if on_user is not None:
        on_user(0, total, written)
    for index, user in enumerate(users, start=1):
        written += close_one(db, user, year, month, actor_id)
        if on_user is not None:
            on_user(index, total, written)
    return written


def recalculate_user_from(db: Session, user: User, year: int, month: int, actor_id: int | None) -> None:
    carried = drop_cap_carryovers(db, user)
    if carried is not None and (carried.year, carried.month) < (year, month):
        year, month = carried.year, carried.month
    latest = db.scalar(
        select(MonthClosing)
        .where(MonthClosing.user_id == user.id)
        .order_by(MonthClosing.year.desc(), MonthClosing.month.desc())
    )
    if latest is None:
        return
    if (latest.year, latest.month) < (year, month):
        return
    _total, snapshots = _walk(db, user, month_end(latest.year, latest.month))
    _store(
        db,
        user,
        snapshots,
        actor_id,
        (year, month),
        create=False,
        zero_flex=bool(user.skip_flex_on_close),
    )


def recalculate_pairs(
    db: Session,
    pairs: list[tuple[int, int, int]],
    actor_id: int | None,
    on_user=None,
) -> None:
    total = len(pairs)
    if on_user is not None:
        on_user(0, total)
    for index, (user_id, year, month) in enumerate(pairs, start=1):
        user = db.get(User, user_id)
        if user is not None:
            recalculate_user_from(db, user, year, month, actor_id)
        if on_user is not None:
            on_user(index, total)


def drop_closings_before(db: Session, year: int, month: int) -> int:
    rows = list(
        db.scalars(
            select(MonthClosing).where(
                or_(
                    MonthClosing.year < year,
                    and_(MonthClosing.year == year, MonthClosing.month < month),
                )
            )
        )
    )
    for row in rows:
        db.delete(row)
    return len(rows)


def listed_total(db: Session, user: User, today: date) -> float | None:
    """Gesamtsaldo für Listen. Ohne Abschluss und bei langer Historie nicht die ganzen Jahre lesen."""
    last = employment_end(user, today)
    start = calc_start(db, user)
    if _latest_usable(db, user.id, last, start) is None and (last - start).days > 120:
        return None
    return flex_as_of(db, user, last)


def listed_totals(
    db: Session,
    users: list[User],
    today: date,
    timelines: dict[int, list],
    frozen_map: dict,
) -> dict[int, float | None]:
    """Gesamtsalden für viele Personen mit gebündelten Abfragen.

    Entspricht listed_total je Person: gleiche Abschlussauswahl, gleiche
    Grenzen, gleiche Tagesrechnung — nur laden alle Personen gemeinsam.
    """
    out: dict[int, float | None] = {}
    if not users:
        return out
    ids = [u.id for u in users]
    bounds = {u.id: (calc_start(db, u), employment_end(u, today)) for u in users}
    grouped: dict[int, list[MonthClosing]] = {}
    for row in db.scalars(
        select(MonthClosing)
        .where(MonthClosing.user_id.in_(ids))
        .order_by(MonthClosing.user_id, MonthClosing.year.desc(), MonthClosing.month.desc())
    ):
        grouped.setdefault(row.user_id, []).append(row)
    walkers: list[tuple[User, float, date, date]] = []
    for user in users:
        start, last = bounds[user.id]
        chosen = _pick_usable(grouped.get(user.id, []), last, start)
        if chosen is None and (last - start).days > 120:
            out[user.id] = None
            continue
        if chosen is not None:
            base = float(chosen.flex_hours)
            calc_from = month_end(chosen.year, chosen.month) + timedelta(days=1)
        else:
            if last < start:
                floor = start - timedelta(days=1)
                out[user.id] = opening_hours(user) if last >= floor else 0.0
                continue
            base = opening_hours(user)
            calc_from = start
        if calc_from > last:
            out[user.id] = base
            continue
        end = min(last, employment_end(user, last))
        if end < calc_from:
            out[user.id] = base
            continue
        walkers.append((user, base, calc_from, end))
    if not walkers:
        return out
    lo = min(item[2] for item in walkers)
    hi = max(item[3] for item in walkers)
    return _walk_totals(db, walkers, lo, hi, timelines, frozen_map, out)


def _walk_totals(db, walkers, lo, hi, timelines, frozen_map, out) -> dict[int, float | None]:
    q_lo, q_hi = punches_window_for_month(lo, hi)
    punch_groups: dict[int, list[Punch]] = {}
    for punch in db.scalars(
        select(Punch)
        .where(Punch.user_id.in_([u.id for u, _b, _c, _e in walkers]), Punch.server_time >= q_lo, Punch.server_time < q_hi)
        .order_by(Punch.server_time, Punch.id)
    ):
        punch_groups.setdefault(punch.user_id, []).append(punch)
    absences: dict[tuple[int, date], Absence] = {}
    for row in db.scalars(
        select(Absence).where(
            Absence.user_id.in_([u.id for u, _b, _c, _e in walkers]), Absence.day >= lo, Absence.day <= hi
        )
    ):
        absences[(row.user_id, row.day)] = row
    day_models = load_day_model_map(db, [u.id for u, _b, _c, _e in walkers], lo, hi)
    cal = calendar_map(db, lo, hi)
    entry_sums: dict[int, list[tuple[date, float]]] = {}
    for uid, day, total in db.execute(
        select(AccountEntry.user_id, AccountEntry.day, func.sum(AccountEntry.amount)).where(
            AccountEntry.kind == "time",
            AccountEntry.user_id.in_([u.id for u, _b, _c, _e in walkers]),
            AccountEntry.day >= lo,
            AccountEntry.day <= hi,
        ).group_by(AccountEntry.user_id, AccountEntry.day)
    ):
        entry_sums.setdefault(uid, []).append((day, float(total or 0.0)))
    for user, base, calc_from, end in walkers:
        own = punches_window_for_month(calc_from, end)
        index = PunchIndex(punch_groups.get(user.id, []), window=own)
        timeline = timelines.get(user.id, [])
        worked = 0.0
        cur = calc_from
        while cur <= end:
            summary = summarize_user_day(
                user,
                index,
                cur,
                timeline,
                absence=absences.get((user.id, cur)),
                calendar=cal.get(cur),
                frozen=frozen_map.get((user.id, cur.year, cur.month)),
                model_override=day_models.get((user.id, cur)),
            )
            worked += float(summary.get("delta_hours") or 0)
            cur += timedelta(days=1)
        entries = sum(amount for day, amount in entry_sums.get(user.id, []) if calc_from <= day <= end)
        out[user.id] = base + worked + entries
    return out


def refresh_closed_day(db: Session, user: User, day: date, actor_id: int | None) -> None:
    hit = affected_closing(db, user.id, day)
    if hit is not None:
        recalculate_user_from(db, user, hit[0], hit[1], actor_id)
