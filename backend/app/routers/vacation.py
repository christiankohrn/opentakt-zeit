from __future__ import annotations

"""Urlaub beantragen und entscheiden.

Ein genehmigter Antrag trägt nur Tage ein, die Urlaub kosten. Wochenenden,
Feiertage und Tage ohne Sollzeit bleiben frei.
"""

import json
from datetime import date, timedelta

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from sqlalchemy import delete, func, select, update
from sqlalchemy.orm import Session, selectinload

from app.auth import as_local, current_user, now_utc, require_hr
from app.balance import is_employed
from app.closings import recalculate_pairs, require_open
from app.database import get_db
from app.models import Absence, AuditEvent, DayAcceptance, User, VacationRequest
from app.reports import vacation_free_days, vacation_planner_report
from app.schemas import VacationApproveIn, VacationRejectIn, VacationRequestIn

router = APIRouter(tags=["vacation"])

MAX_DAYS = 90
ABSENCE_DE = {
    "sick": "Krankheit",
    "school": "Schule",
    "special_leave": "Sonderurlaub",
    "comp_time": "Zeitausgleich",
    "holiday": "ein freier Tag",
}


def _today() -> date:
    return as_local(now_utc()).date()


def _user(db: Session, user_id: int) -> User:
    user = db.scalar(
        select(User).options(selectinload(User.work_model), selectinload(User.department)).where(User.id == user_id)
    )
    if user is None:
        raise HTTPException(404, "Nicht gefunden")
    return user


def _span(start: date, end: date) -> list[date]:
    return [start + timedelta(days=i) for i in range((end - start).days + 1)]


def _cost_days(db: Session, user: User, start: date, end: date) -> list[date]:
    """Tage im Zeitraum, die vom Urlaubskonto abgehen."""
    free = vacation_free_days(db, [user], start, end)[user.id]
    return [day for day in _span(start, end) if day not in free and is_employed(user, day)]


def _quota(db: Session, user: User, year: int) -> dict:
    report = vacation_planner_report(db, date(year, 1, 1), date(year, 12, 31), {user.id})
    row = report["people"][0] if report["people"] else {}
    return {
        "year": year,
        "allowance": row.get("vacation_allowance"),
        "taken": row.get("vacation_taken", 0),
        "planned": row.get("vacation_planned", 0),
        "remaining": row.get("vacation_remaining"),
    }


def _remaining_after(db: Session, user: User, start: date, end: date) -> float | None:
    """Resturlaub im Jahr des Beginns, wenn der Zeitraum zusätzlich eingetragen wird."""
    remaining = _quota(db, user, start.year)["remaining"]
    if remaining is None:
        return None
    days = [day for day in _cost_days(db, user, start, end) if day.year == start.year]
    booked = set(
        db.scalars(
            select(Absence.day).where(
                Absence.user_id == user.id, Absence.kind == "vacation", Absence.day.in_(days)
            )
        )
    )
    return remaining - len([day for day in days if day not in booked])


def _out(db: Session, row: VacationRequest, user: User) -> dict:
    return {
        "id": row.id,
        "start": row.start.isoformat(),
        "end": row.end.isoformat(),
        "days": len(_cost_days(db, user, row.start, row.end)),
        "note": row.note or "",
        "status": row.status,
        "decision_note": row.decision_note or "",
        "created_at": row.created_at.isoformat(),
    }


def _upcoming(db: Session, user: User, today: date) -> list[dict]:
    """Eingetragener Urlaub ab heute. Freie Tage dazwischen trennen einen Block nicht."""
    days = list(
        db.scalars(
            select(Absence.day)
            .where(Absence.user_id == user.id, Absence.kind == "vacation", Absence.day >= today)
            .order_by(Absence.day)
        )
    )
    if not days:
        return []
    free = vacation_free_days(db, [user], days[0], days[-1])[user.id]
    blocks: list[dict] = []
    for day in days:
        cost = 0 if day in free else 1
        last = blocks[-1] if blocks else None
        if last and all(gap in free for gap in _span(last["end"] + timedelta(days=1), day - timedelta(days=1))):
            last["end"] = day
            last["days"] += cost
        else:
            blocks.append({"start": day, "end": day, "days": cost})
    return [{**b, "start": b["start"].isoformat(), "end": b["end"].isoformat()} for b in blocks if b["days"]]


def _audit(db: Session, actor: User, action: str, row: VacationRequest, **extra) -> None:
    db.add(
        AuditEvent(
            actor_id=actor.id,
            action=action,
            entity_type="user",
            entity_id=str(row.user_id),
            payload=json.dumps(
                {"request": row.id, "start": row.start.isoformat(), "end": row.end.isoformat(), **extra},
                ensure_ascii=False,
            ),
        )
    )


@router.get("/me/vacation")
def my_vacation(
    request: Request,
    db: Session = Depends(get_db),
    year: int | None = Query(default=None, ge=2000, le=2100),
):
    user = _user(db, current_user(request, db).id)
    today = _today()
    rows = db.scalars(
        select(VacationRequest)
        .where(VacationRequest.user_id == user.id, VacationRequest.status != "withdrawn")
        .order_by(VacationRequest.start.desc(), VacationRequest.id.desc())
        .limit(20)
    )
    return {
        **_quota(db, user, year or today.year),
        "requests": [_out(db, row, user) for row in rows],
        "upcoming": _upcoming(db, user, today),
    }


@router.get("/me/vacation-preview")
def preview_request(start: date, end: date, request: Request, db: Session = Depends(get_db)):
    user = _user(db, current_user(request, db).id)
    if end < start or (end - start).days > MAX_DAYS:
        return {"days": 0, "year": start.year, "remaining_after": None}
    return {
        "days": len(_cost_days(db, user, start, end)),
        "year": start.year,
        "remaining_after": _remaining_after(db, user, start, end),
    }


@router.post("/me/vacation-requests", status_code=201)
def create_request(payload: VacationRequestIn, request: Request, db: Session = Depends(get_db)):
    user = _user(db, current_user(request, db).id)
    if payload.end < payload.start:
        raise HTTPException(400, "Ende liegt vor dem Beginn")
    if payload.start < _today():
        raise HTTPException(400, "Urlaub lässt sich nur ab heute beantragen. Ältere Tage trägt die Personalabteilung ein.")
    if (payload.end - payload.start).days > MAX_DAYS:
        raise HTTPException(400, f"Maximal {MAX_DAYS} Tage am Stück")
    days = _cost_days(db, user, payload.start, payload.end)
    if not days:
        raise HTTPException(400, "In diesem Zeitraum liegt kein Arbeitstag.")
    double = db.scalar(
        select(VacationRequest.id).where(
            VacationRequest.user_id == user.id,
            VacationRequest.status == "open",
            VacationRequest.start <= payload.end,
            VacationRequest.end >= payload.start,
        )
    )
    if double:
        raise HTTPException(409, "Für diesen Zeitraum gibt es schon einen offenen Antrag.")
    booked = set(db.scalars(select(Absence.day).where(Absence.user_id == user.id, Absence.day.in_(days))))
    if len(booked) == len(days):
        raise HTTPException(409, "Dieser Zeitraum ist schon eingetragen.")
    row = VacationRequest(
        user_id=user.id,
        start=payload.start,
        end=payload.end,
        note=(payload.note or "").strip() or None,
    )
    db.add(row)
    db.flush()
    _audit(db, user, "vacation.request", row)
    db.commit()
    return _out(db, row, user)


@router.delete("/me/vacation-requests/{request_id}")
def withdraw_request(request_id: int, request: Request, db: Session = Depends(get_db)):
    user = current_user(request, db)
    row = db.get(VacationRequest, request_id)
    if row is None or row.user_id != user.id:
        raise HTTPException(404, "Nicht gefunden")
    _close(db, row, "withdrawn", user, None)
    _audit(db, user, "vacation.withdraw", row)
    db.commit()
    return {"ok": True}


def _close(db: Session, row: VacationRequest, status: str, actor: User, note: str | None) -> None:
    """Offenen Antrag abschließen. Nur einer gewinnt, wenn zwei gleichzeitig entscheiden."""
    done = db.execute(
        update(VacationRequest)
        .where(VacationRequest.id == row.id, VacationRequest.status == "open")
        .values(status=status, decided_by_id=actor.id, decided_at=now_utc(), decision_note=note)
    )
    if done.rowcount != 1:
        db.rollback()
        raise HTTPException(409, "Über diesen Antrag wurde schon entschieden.")


def _open_request(db: Session, request_id: int, actor: User) -> VacationRequest:
    row = db.get(VacationRequest, request_id)
    if row is None:
        raise HTTPException(404, "Nicht gefunden")
    if row.user_id == actor.id and actor.role != "admin":
        raise HTTPException(403, "Über den eigenen Antrag entscheidet jemand anderes.")
    if row.status != "open":
        raise HTTPException(409, "Über diesen Antrag wurde schon entschieden.")
    return row


@router.get("/hr/vacation-requests/count")
def count_open(request: Request, db: Session = Depends(get_db)):
    require_hr(current_user(request, db))
    return {"open": db.scalar(select(func.count(VacationRequest.id)).where(VacationRequest.status == "open")) or 0}


@router.get("/hr/vacation-requests")
def list_requests(request: Request, db: Session = Depends(get_db)):
    actor = require_hr(current_user(request, db))
    rows = list(
        db.scalars(
            select(VacationRequest)
            .where(VacationRequest.status == "open")
            .order_by(VacationRequest.start, VacationRequest.id)
        )
    )
    out = []
    for row in rows:
        user = _user(db, row.user_id)
        away = []
        if user.department_id is not None:
            away = list(
                db.scalars(
                    select(User.display_name)
                    .join(Absence, Absence.user_id == User.id)
                    .where(
                        User.department_id == user.department_id,
                        User.id != user.id,
                        Absence.day >= row.start,
                        Absence.day <= row.end,
                    )
                    .distinct()
                    .order_by(User.display_name)
                )
            )
        out.append(
            {
                **_out(db, row, user),
                "user_id": user.id,
                "display_name": user.display_name,
                "department_name": user.department.name if user.department else None,
                "remaining_year": row.start.year,
                "remaining_after": _remaining_after(db, user, row.start, row.end),
                "away": away,
                "own": user.id == actor.id and actor.role != "admin",
            }
        )
    return out


@router.post("/hr/vacation-requests/{request_id}/approve")
def approve_request(
    request_id: int, payload: VacationApproveIn, request: Request, db: Session = Depends(get_db)
):
    actor = require_hr(current_user(request, db))
    row = _open_request(db, request_id, actor)
    user = _user(db, row.user_id)
    days = _cost_days(db, user, row.start, row.end)
    existing = {
        a.day: a.kind for a in db.scalars(select(Absence).where(Absence.user_id == user.id, Absence.day.in_(days)))
    }
    for day, kind in sorted(existing.items()):
        if kind != "vacation":
            label = ABSENCE_DE.get(kind, "eine Abwesenheit")
            raise HTTPException(409, f"Am {day:%d.%m.%Y} ist schon {label} eingetragen. Bitte zuerst klären.")
    fresh = [day for day in days if day not in existing]
    recalc = require_open(db, [(user.id, day) for day in fresh], payload.confirm_closed)
    _close(db, row, "approved", actor, None)
    for day in fresh:
        db.add(Absence(user_id=user.id, day=day, kind="vacation", created_by_id=actor.id))
    db.execute(delete(DayAcceptance).where(DayAcceptance.user_id == user.id, DayAcceptance.day.in_(fresh)))
    _audit(db, actor, "vacation.approve", row, days=len(fresh))
    db.flush()
    recalculate_pairs(db, recalc, actor.id)
    db.commit()
    return {"ok": True, "days": len(fresh)}


@router.post("/hr/vacation-requests/{request_id}/reject")
def reject_request(request_id: int, payload: VacationRejectIn, request: Request, db: Session = Depends(get_db)):
    actor = require_hr(current_user(request, db))
    row = _open_request(db, request_id, actor)
    reason = payload.reason.strip()
    if len(reason) < 3:
        raise HTTPException(400, "Bitte einen Grund angeben.")
    _close(db, row, "rejected", actor, reason)
    _audit(db, actor, "vacation.reject", row, reason=reason)
    db.commit()
    return {"ok": True}
