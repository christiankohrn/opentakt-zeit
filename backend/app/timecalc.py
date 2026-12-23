from __future__ import annotations

import json
from bisect import bisect_left
from datetime import date, datetime, timedelta
from functools import lru_cache
from itertools import islice
from zoneinfo import ZoneInfo

from app.auth import as_local, local_day_bounds, local_tz
from app.models import Punch, WorkModel

KINDS = ("in", "out", "break_start", "break_end")
VALID_TRANSITIONS = {
    "away": {"in"},
    "in": {"out", "break_start"},
    "break": {"break_end", "out"},
}


def _status_from_ordered(active) -> str:
    """Zustand nach zeitlich sortierten, gültigen Buchungen."""
    state = "away"
    for p in active:
        if p.kind not in VALID_TRANSITIONS.get(state, set()):
            continue
        if p.kind == "in":
            state = "in"
        elif p.kind == "break_start":
            state = "break"
        elif p.kind == "break_end":
            state = "in"
        elif p.kind == "out":
            state = "away"
    return state


def status_from_punches(punches: list[Punch]) -> str:
    """Zustand nach den Buchungen. Eine Pause nach dem Gehen öffnet den Tag nicht wieder."""
    active = [p for p in punches if p.voided_at is None]
    active.sort(key=lambda p: _as_utc(p.server_time))
    return _status_from_ordered(active)


def allowed_kinds(state: str) -> list[str]:
    return sorted(VALID_TRANSITIONS.get(state, set()))


def stamped_break_minutes(events: list[Punch]) -> int:
    """Dauer der Paare Pause Beginn/Ende, auch zwischen Gehen und Kommen."""
    pause = timedelta(0)
    open_break: datetime | None = None
    for punch in events:
        t = _as_minute(punch.server_time)
        if punch.kind == "break_start":
            open_break = t
        elif punch.kind == "break_end" and open_break is not None:
            if t > open_break:
                pause += t - open_break
            open_break = None
    return int(pause.total_seconds() // 60)


DEFAULT_BREAK_RULES: tuple[dict[str, int], ...] = (
    {"after_hours": 6, "minutes": 30},
    {"after_hours": 9, "minutes": 45},
)


def default_break_steps() -> list[tuple[int, int]]:
    return [(int(item["after_hours"]) * 60, int(item["minutes"])) for item in DEFAULT_BREAK_RULES]


def break_mode_of(model: object | None) -> str:
    mode = getattr(model, "break_mode", None) if model is not None else None
    if mode == "fixed":
        return "fixed"
    if mode == "full":
        return "full"
    return "threshold"


def fixed_break_window(model: object | None, day: date) -> tuple[str, str] | None:
    """Hinterlegte Pause dieses Wochentags, von/bis als HH:MM."""
    raw = getattr(model, "fixed_breaks", None) if model is not None else None
    if raw is None or raw == "":
        return None
    if isinstance(raw, str):
        raw = _loads_cached(raw)
        if raw is _JSON_ERROR:
            return None
    if not isinstance(raw, dict):
        return None
    slot = raw.get(_WEEKDAYS[day.weekday()])
    if not isinstance(slot, dict):
        return None
    start = str(slot.get("start") or "").strip()
    end = str(slot.get("end") or "").strip()
    if not start or not end or start >= end:
        return None
    return start, end


def _at_clock(day: date, value: str) -> datetime:
    hour, minute = (int(part) for part in value.split(":", 1))
    local = datetime(day.year, day.month, day.day, hour, minute, tzinfo=local_tz())
    return _as_minute(local)


def fixed_break_for_day(model: object | None, day: date, shift_name: str | None) -> tuple[str, str] | None:
    """Pause der erkannten Schicht. Ohne eigene Pause gilt die Pause des Modells."""
    key = _WEEKDAYS[day.weekday()]
    specified = False
    chosen: tuple[str, str] | None = None
    chosen_explicit = False
    matched = False
    for slot in _shift_data(model):
        if not isinstance(slot, dict):
            continue
        days = slot.get("days") if isinstance(slot.get("days"), dict) else {}
        cell = days.get(key) if isinstance(days, dict) else None
        if not isinstance(cell, dict):
            cell = {}
        explicit = "pause_start" in cell or "pause_end" in cell
        window = _pause_clock(cell) if explicit else None
        if explicit:
            specified = True
        if shift_name is not None and str(slot.get("name") or "") == shift_name:
            matched = True
            chosen_explicit = explicit
            chosen = window
    if shift_name and matched and chosen_explicit:
        return chosen
    if specified:
        return None
    return fixed_break_window(model, day)


def pause_shift_name(
    model: object | None,
    day: date,
    first_in: datetime | None,
    last_out: datetime | None,
) -> str | None:
    """Schicht, deren Pause in der Anwesenheit liegt. Nur wenn kein Schichtbeginn zum Zuordnen da ist."""
    if first_in is None or last_out is None or last_out <= first_in:
        return None
    key = _WEEKDAYS[day.weekday()]
    middle = first_in + (last_out - first_in) / 2
    best: tuple[tuple[int, int], str] | None = None
    for slot in _shift_data(model):
        if not isinstance(slot, dict):
            continue
        days = slot.get("days") if isinstance(slot.get("days"), dict) else {}
        cell = days.get(key) if isinstance(days, dict) else None
        if not isinstance(cell, dict):
            continue
        window = _pause_clock(cell)
        if window is None:
            continue
        start = _at_clock(day, window[0])
        end = _at_clock(day, window[1])
        overlap = min(end, last_out) - max(start, first_in)
        minutes = int(overlap.total_seconds() // 60)
        if minutes <= 0:
            continue
        distance = abs(int((start - middle).total_seconds()))
        rank = (minutes, -distance)
        name = str(slot.get("name") or "")
        if best is None or rank > best[0]:
            best = (rank, name)
    return None if best is None else best[1]


def _pause_clock(cell: dict) -> tuple[str, str] | None:
    start = str(cell.get("pause_start") or "").strip()
    end = str(cell.get("pause_end") or "").strip()
    if not start or not end or start >= end:
        return None
    return start, end


def _weekday_has_shift_pause(model: object | None, day: date) -> bool:
    """Feste Pause an diesem Wochentag. Nur dann wird ohne Korridor gerastert."""
    if break_mode_of(model) != "fixed":
        return False
    key = _WEEKDAYS[day.weekday()]
    for slot in _shift_data(model):
        if not isinstance(slot, dict):
            continue
        days = slot.get("days") if isinstance(slot.get("days"), dict) else {}
        cell = days.get(key) if isinstance(days, dict) else None
        if isinstance(cell, dict) and _pause_clock(cell) is not None:
            return True
    return False


def fixed_break_minutes(
    day: date,
    spans: list[tuple[datetime, datetime]],
    breaks: list[tuple[datetime, datetime]],
    window: tuple[str, str] | None,
) -> int:
    """Gearbeitete Minuten innerhalb der hinterlegten Pause. Eine Stempelpause darin zählt nicht doppelt."""
    if window is None:
        return 0
    start = _at_clock(day, window[0])
    end = _at_clock(day, window[1])
    return max(0, _covered_minutes(spans, start, end) - _covered_minutes(breaks, start, end))


def break_steps(model: object | None) -> list[tuple[int, int]]:
    """Schwellen (ab Minute, Mindestpause). Leer heißt: keine Mindestpause."""
    raw = getattr(model, "break_rules", None) if model is not None else None
    if raw is None or raw == "":
        return default_break_steps()
    if isinstance(raw, str):
        raw = _loads_cached(raw)
        if raw is _JSON_ERROR:
            return default_break_steps()
    if not isinstance(raw, list):
        return default_break_steps()
    steps: list[tuple[int, int]] = []
    for item in raw:
        if not isinstance(item, dict):
            continue
        after = item.get("after_hours")
        minutes = item.get("minutes")
        if after is None or minutes is None:
            continue
        try:
            after_minutes = int(round(float(after) * 60))
            need = int(minutes)
        except (TypeError, ValueError):
            continue
        if need <= 0 or after_minutes < 0:
            continue
        steps.append((after_minutes, need))
    steps.sort()
    return steps


def stamped_break_intervals(events: list[Punch]) -> list[tuple[datetime, datetime]]:
    """Paare Pause Beginn/Ende, auch zwischen Gehen und Kommen."""
    intervals: list[tuple[datetime, datetime]] = []
    open_break: datetime | None = None
    for punch in events:
        t = _as_minute(punch.server_time)
        if punch.kind == "break_start":
            open_break = t
        elif punch.kind == "break_end" and open_break is not None:
            if t > open_break:
                intervals.append((open_break, t))
            open_break = None
    return intervals


def _covered_minutes(blocks: list[tuple[datetime, datetime]], start: datetime, end: datetime) -> int:
    """Minuten von start bis end, die irgendein Block trifft. Überlappungen zählen einmal."""
    clipped: list[tuple[datetime, datetime]] = []
    for lo, hi in blocks:
        begin = max(lo, start)
        finish = min(hi, end)
        if finish > begin:
            clipped.append((begin, finish))
    clipped.sort()
    total = 0
    cursor: datetime | None = None
    for begin, finish in clipped:
        if cursor is None or begin >= cursor:
            total += int((finish - begin).total_seconds() // 60)
            cursor = finish
        elif finish > cursor:
            total += int((finish - cursor).total_seconds() // 60)
            cursor = finish
    return total


def window_break_minutes(
    anchor: datetime | None,
    spans: list[tuple[datetime, datetime]],
    breaks: list[tuple[datetime, datetime]],
    work_minutes: int,
    last_out: datetime | None,
    steps: list[tuple[int, int]] | None = None,
    credited_pause: int = 0,
    full: bool = False,
) -> int:
    """Mindestpause als Uhrzeitfenster: Beginn plus Schwelle, Dauer der hinterlegten Pause.

    Eine Schwelle gilt erst, wenn die Arbeitszeit sie überschreitet. Wer im Fenster
    noch anwesend ist und danach weiterarbeitet, verliert die volle Pause. Eine
    Lücke am Anfang des Fensters kürzt sie nicht. Eine gestempelte Pause zählt auf
    die Zeit über der Schwelle an. Reicht der Rest nicht für die volle Pause,
    bleibt die Ist-Zeit auf der Schwelle. Wer im Fenster Feierabend macht, verliert
    nur die Zeit bis zum Gehen. Die höhere Schwelle ersetzt die niedrigere erst,
    wenn ihr Fenster mehr Minuten trifft.

    Bei voller Pause gilt die Stufe schon bei genau dieser Arbeitszeit, und es
    werden die ganzen Minuten abgezogen, auch bei früherem Feierabend.
    """
    if anchor is None and not full:
        return 0
    rules = default_break_steps() if steps is None else steps
    blocks = [*spans, *breaks]
    owed = 0
    for after, need in rules:
        reached = work_minutes >= after if full else work_minutes > after
        if not reached:
            continue
        if full:
            owed = max(owed, need)
            continue
        window_start = anchor + timedelta(minutes=after)
        window_end = window_start + timedelta(minutes=need)
        covered = _covered_minutes(blocks, window_start, window_end)
        if covered <= 0:
            continue
        if last_out is not None and last_out >= window_end:
            step_owed = need
        else:
            step_owed = covered
        # Nach dem Fenster geleistete Minuten bleiben erhalten. Die gestempelte
        # Pause zählt dabei mit, sonst würde sie die fehlenden Minuten verschlucken.
        if last_out is not None and last_out > window_end:
            step_owed = min(step_owed, work_minutes + credited_pause - after)
        owed = max(owed, step_owed)
    return owed


def break_warning_codes(
    work_minutes: int,
    pause_minutes: int,
    steps: list[tuple[int, int]],
    full: bool = False,
) -> list[str]:
    codes: list[str] = []
    for after, need in steps:
        reached = work_minutes >= after if full else work_minutes > after
        if not reached or pause_minutes >= need:
            continue
        if after == 6 * 60 and need == 30:
            codes.append("break_short")
        elif after == 9 * 60 and need == 45:
            codes.append("break_short_9h")
        else:
            hours = after / 60
            token = str(int(hours)) if hours.is_integer() else f"{hours:.2f}".rstrip("0").rstrip(".")
            codes.append(f"break_short:{need}:{token}")
    return codes


_WEEKDAYS = ("mon", "tue", "wed", "thu", "fri", "sat", "sun")


def _clock_minutes(value: object) -> int | None:
    if not isinstance(value, str) or ":" not in value:
        return None
    hour, minute = value.split(":", 1)
    try:
        total = int(hour) * 60 + int(minute)
    except ValueError:
        return None
    if 0 <= total < 24 * 60:
        return total
    return None


def _shift_data(model) -> list:
    raw = getattr(model, "shifts", None) or ""
    if isinstance(raw, list):
        data = raw
    elif isinstance(raw, str) and raw.strip():
        data = _loads_cached(raw)
        if data is _JSON_ERROR:
            return []
    else:
        return []
    return data if isinstance(data, list) else []


def _shift_rows(model, day: date) -> list[tuple[str, int, int]]:
    """Korridore der Schichten an diesem Wochentag. Leere Tage liefern nichts."""
    key = _WEEKDAYS[day.weekday()]
    rows: list[tuple[str, int, int]] = []
    for slot in _shift_data(model):
        if not isinstance(slot, dict):
            continue
        days = slot.get("days") if isinstance(slot.get("days"), dict) else None
        if days is not None:
            cell = days.get(key) or {}
            if not isinstance(cell, dict):
                continue
            start = _clock_minutes(cell.get("start"))
            end = _clock_minutes(cell.get("end"))
        else:
            start = _clock_minutes(slot.get("start"))
            end = _clock_minutes(slot.get("end"))
        if start is None or end is None or start == end:
            continue
        rows.append((str(slot.get("name") or ""), start, end))
    return rows


def _nearest_shift(minute: int, rows: list[tuple[str, int, int]]) -> tuple[str, int, int]:
    def distance(start: int) -> int:
        delta = abs(minute - start)
        return min(delta, 24 * 60 - delta)

    return min(rows, key=lambda row: (distance(row[1]), row[1], row[0]))


def _open_shift_in(punches: list[Punch]) -> datetime | None:
    started: datetime | None = None
    state = "away"
    for punch in sorted(punches, key=lambda item: _as_utc(item.server_time)):
        if punch.kind == "in":
            state = "in"
            started = punch.server_time
        elif punch.kind == "break_start" and state == "in":
            state = "break"
        elif punch.kind == "break_end" and state == "break":
            state = "in"
        elif punch.kind == "out":
            state = "away"
            started = None
    return started if state in {"in", "break"} else None


def _before_corridor(minute: int, start: int | None, end: int | None) -> bool:
    if start is None:
        return False
    if end is None or end > start:
        return minute < start
    return end < minute < start


def _after_corridor(minute: int, start: int | None, end: int | None) -> bool:
    if end is None:
        return False
    if start is None or end > start:
        return minute > end
    return end < minute < start


def _corridor_bounds(model, day: date) -> tuple[int | None, int | None]:
    raw = getattr(model, "booking_corridor", None) or ""
    if isinstance(raw, dict):
        data = raw
    elif isinstance(raw, str) and raw.strip():
        data = _loads_cached(raw)
        if data is _JSON_ERROR:
            return None, None
    else:
        return None, None
    slot = data.get(_WEEKDAYS[day.weekday()]) or {}
    if not isinstance(slot, dict):
        return None, None
    return _clock_minutes(slot.get("start")), _clock_minutes(slot.get("end"))


def _grid_minute(minute: int, step: int, threshold: int) -> int:
    """Rasterrundung. Die Schwellenminute rundet noch ab, samt ihrer Sekunden.

    Sekunden sind hier schon abgeschnitten. Bei Schwelle 2 bleibt 2:59 unten,
    ab der nächsten vollen Minute (3:00) wird aufgerundet.
    """
    if step <= 0:
        return minute
    offset = minute % step
    if offset <= threshold:
        return minute - offset
    return minute + (step - offset)


def _near(minute: int, bound: int, before: int, after: int) -> bool:
    if before <= 0 and after <= 0:
        return False
    delta = minute - bound
    return -before <= delta <= after


def _shift_to_minute(t: datetime, minute_of_day: int) -> datetime:
    local = as_local(t)
    current = local.hour * 60 + local.minute
    return _as_minute(t + timedelta(minutes=minute_of_day - current))


def credit_start(
    t: datetime,
    model,
    day: date,
    bounds: tuple[int | None, int | None] | None = None,
    comp_time: bool = False,
) -> datetime:
    """Erstes Kommen: vor dem Korridor zählt nicht, Fenster zieht auf den Beginn, sonst Raster.

    Mit Zeitausgleich entfällt das Raster. Korridor und das Fenster um den Arbeitsbeginn bleiben.
    """
    local = as_local(t)
    minute = local.hour * 60 + local.minute
    start, end = bounds if bounds is not None else _corridor_bounds(model, day)
    before = int(getattr(model, "round_start_before", 0) or 0)
    after = int(getattr(model, "round_start_after", 0) or 0)
    pinned = False
    if _before_corridor(minute, start, end) and start is not None:
        minute = start
        pinned = True
    elif start is not None and _near(minute, start, before, after):
        minute = start
        pinned = True
    if not pinned and not comp_time:
        minute = _grid_minute(
            minute,
            int(getattr(model, "round_first_step", 0) or 0),
            int(getattr(model, "round_first_threshold", 0) or 0),
        )
    return _shift_to_minute(t, minute)


def credit_end(
    t: datetime,
    model,
    day: date,
    bounds: tuple[int | None, int | None] | None = None,
) -> datetime:
    """Letztes Gehen: nach dem Korridor zählt nicht, Fenster zieht auf das Ende, sonst Raster."""
    local = as_local(t)
    minute = local.hour * 60 + local.minute
    start, end = bounds if bounds is not None else _corridor_bounds(model, day)
    before = int(getattr(model, "round_end_before", 0) or 0)
    after = int(getattr(model, "round_end_after", 0) or 0)
    pinned = False
    if _after_corridor(minute, start, end) and end is not None:
        minute = end
        pinned = True
    elif end is not None and _near(minute, end, before, after):
        minute = end
        pinned = True
    if not pinned:
        minute = _grid_minute(
            minute,
            int(getattr(model, "round_last_step", 0) or 0),
            int(getattr(model, "round_last_threshold", 0) or 0),
        )
        if _after_corridor(minute, start, end) and end is not None:
            minute = end
    return _shift_to_minute(t, minute)


def punches_window_for_month(start: date, last: date) -> tuple[datetime, datetime]:
    """Include the neighbouring days so night shifts across midnight are visible."""
    q_start, _ = local_day_bounds(start - timedelta(days=1))
    _, q_end = local_day_bounds(last + timedelta(days=1))
    return q_start, q_end


def model_on_day(
    timeline: list[tuple[date, WorkModel | None]],
    day: date,
    fallback: WorkModel | None = None,
) -> WorkModel | None:
    current = fallback
    for start, model in timeline:
        if start <= day:
            current = model
        else:
            break
    return current


def soll_hours(model: WorkModel | None, day: date) -> float:
    if not model:
        return 0.0
    mapping = {
        0: model.hours_mon,
        1: model.hours_tue,
        2: model.hours_wed,
        3: model.hours_thu,
        4: model.hours_fri,
        5: model.hours_sat,
        6: model.hours_sun,
    }
    return float(mapping[day.weekday()])


@lru_cache(maxsize=131072)
def _as_utc(dt: datetime) -> datetime:
    if dt.tzinfo is None:
        return dt.replace(tzinfo=ZoneInfo("UTC"))
    return dt.astimezone(ZoneInfo("UTC"))


class PunchIndex:
    """Einmal sortierte Stempel eines Zeitraums; Tagesausschnitte per Bisektion.

    Die Reihenfolge entspricht exakt der bisherigen Auswahl: stabile Sortierung
    nach UTC, gleiche Zeitstempel bleiben in Eingabereihenfolge.
    """

    __slots__ = ("active", "active_stamps", "ordered", "stamps")

    def __init__(self, punches, window: tuple[datetime, datetime] | None = None) -> None:
        ordered = sorted(punches, key=lambda p: _as_utc(p.server_time))
        if window is not None:
            keep = [_as_utc(p.server_time) for p in ordered]
            lo = bisect_left(keep, window[0])
            hi = bisect_left(keep, window[1])
            ordered = ordered[lo:hi]
        active = [p for p in ordered if p.voided_at is None]
        self.ordered = ordered
        self.stamps = [_as_utc(p.server_time) for p in ordered]
        self.active = active
        self.active_stamps = [_as_utc(p.server_time) for p in active]

    def in_day(self, start_utc: datetime, end_utc: datetime) -> list[Punch]:
        lo = bisect_left(self.stamps, start_utc)
        hi = bisect_left(self.stamps, end_utc)
        return self.ordered[lo:hi]

    def before(self, start_utc: datetime) -> list[Punch]:
        hi = bisect_left(self.active_stamps, start_utc)
        return self.active[:hi]

    def state_before(self, start_utc: datetime) -> str:
        hi = bisect_left(self.active_stamps, start_utc)
        return _status_from_ordered(islice(self.active, hi))

    def at_after(self, end_utc: datetime) -> list[Punch]:
        lo = bisect_left(self.active_stamps, end_utc)
        return self.active[lo:]

    def continues_after(self, end_utc: datetime) -> bool:
        lo = bisect_left(self.active_stamps, end_utc)
        return lo < len(self.active) and self.active[lo].kind != "in"


@lru_cache(maxsize=131072)
def _as_minute(dt: datetime) -> datetime:
    """Clock minute used for durations. The display already hides seconds."""
    return _as_utc(dt).replace(second=0, microsecond=0)


_JSON_ERROR = object()


@lru_cache(maxsize=4096)
def _loads_cached(raw: str):
    """Gecachtes JSON für Modellregeln. Aufrufer lesen das Ergebnis nur."""
    try:
        return json.loads(raw)
    except json.JSONDecodeError:
        return _JSON_ERROR


def work_intervals(
    punches: list[Punch] | PunchIndex,
    day: date,
    now: datetime | None = None,
) -> list[tuple[datetime, datetime]]:
    """UTC work intervals on this local day, excluding breaks. Open shifts run until min(now, day end)."""
    prepared = punches if isinstance(punches, PunchIndex) else PunchIndex(punches)
    start_utc, end_utc = local_day_bounds(day)
    now = now or datetime.now(tz=ZoneInfo("UTC"))
    events = [p for p in prepared.in_day(start_utc, end_utc) if p.voided_at is None]
    prev_state = prepared.state_before(start_utc)
    intervals: list[tuple[datetime, datetime]] = []
    open_in: datetime | None = start_utc if prev_state == "in" else None
    open_break: datetime | None = start_utc if prev_state == "break" else None
    for p in events:
        t = _as_minute(p.server_time)
        if p.kind == "in":
            # Batch imports store stamps verbatim; a second "in" must not
            # move the start forward and drop the earlier time.
            if open_in is None and open_break is None:
                open_in = t
        elif p.kind == "break_start" and open_in:
            intervals.append((open_in, t))
            open_in = None
            open_break = t
        elif p.kind == "break_end" and open_break:
            open_break = None
            open_in = t
        elif p.kind == "out":
            if open_break:
                open_break = None
            if open_in:
                intervals.append((open_in, t))
                open_in = None
    day_end = _as_minute(min(now, end_utc))
    if open_in:
        if now >= end_utc and not prepared.continues_after(end_utc):
            # Forgotten checkout: the shift was never closed, so the tail
            # until midnight is unknown and must not be credited.
            return intervals
        if day_end > open_in:
            intervals.append((open_in, day_end))
    return intervals


def _consume_open_shift(punches: list[Punch], state: str) -> tuple[list[Punch], list[Punch]]:
    """Punches that finish an open shift, then whatever starts the next one."""
    if state not in {"in", "break"}:
        return [], list(punches)
    taken: list[Punch] = []
    for index, punch in enumerate(punches):
        if punch.kind == "in":
            return taken, list(punches[index:])
        taken.append(punch)
        if punch.kind == "out":
            return taken, list(punches[index + 1 :])
        if punch.kind == "break_start":
            state = "break"
        elif punch.kind == "break_end":
            state = "in"
    return taken, []


def summarize_day(
    punches: list[Punch] | PunchIndex,
    day: date,
    model: WorkModel | None,
    now: datetime | None = None,
    absence=None,
    auto_break: bool = False,
    calendar=None,
    keep_intervals: bool = False,
) -> dict:
    prepared = punches if isinstance(punches, PunchIndex) else PunchIndex(punches)
    start_utc, end_utc = local_day_bounds(day)
    now = now or datetime.now(tz=ZoneInfo("UTC"))
    all_in_day = prepared.in_day(start_utc, end_utc)
    events = [p for p in all_in_day if p.voided_at is None]

    prev_state = prepared.state_before(start_utc)
    has_shifts = bool(_shift_data(model)) if model is not None else False
    day_rows = _shift_rows(model, day) if has_shifts else []
    # Nachtschicht bleibt am Tag des Kommens. Das Gehen am Morgen gehört nicht
    # noch einmal zum Folgetag, auch wenn der Korridor nur an manchen Wochentagen steht.
    carried: list[Punch] = []
    continuation: list[Punch] = []
    if has_shifts and prev_state in {"in", "break"}:
        carried, events = _consume_open_shift(events, prev_state)
        prev_state = "away"
    if has_shifts:
        state = prev_state
        for punch in events:
            if punch.kind == "in":
                state = "in"
            elif punch.kind == "break_start" and state == "in":
                state = "break"
            elif punch.kind == "break_end" and state == "break":
                state = "in"
            elif punch.kind == "out":
                state = "away"
        if state in {"in", "break"}:
            taken, _rest = _consume_open_shift(prepared.at_after(end_utc), state)
            if any(p.kind == "out" for p in taken):
                continuation = taken
                events = [*events, *continuation]

    work = timedelta(0)
    pause = timedelta(0)
    segments: list[tuple[datetime, datetime]] = []
    open_in: datetime | None = None
    open_break: datetime | None = None
    first_in: datetime | None = None
    last_out: datetime | None = None
    # Kommen bis Gehen, die Pause dazwischen bleibt im Fenster. Eine Lücke
    # zwischen Gehen und dem nächsten Kommen ist nicht anwesend.
    spans: list[tuple[datetime, datetime]] = []
    span_open: datetime | None = None
    still_open = False
    if prev_state == "in":
        open_in = start_utc
        first_in = start_utc
        span_open = start_utc
    elif prev_state == "break":
        open_break = start_utc
        span_open = start_utc

    first_in_punch = next((p for p in events if p.kind == "in"), None)
    last_out_punch = next((p for p in reversed(events) if p.kind == "out"), None)
    comp_time = absence is not None and getattr(absence, "kind", None) == "comp_time"
    active_bounds: tuple[int | None, int | None] | None = None
    shift_names: list[str] = []
    if has_shifts and prev_state in {"in", "break"}:
        origin = _open_shift_in(prepared.before(start_utc))
        if origin is not None:
            local = as_local(origin)
            origin_rows = _shift_rows(model, local.date())
            if origin_rows:
                name, start, end = _nearest_shift(local.hour * 60 + local.minute, origin_rows)
                active_bounds = (start, end)
                shift_names.append(name)

    for p in events:
        t = _as_minute(p.server_time)
        if p.kind == "in" and open_in is None and open_break is None and has_shifts:
            # Eine zweite Schicht am selben Tag gibt es nicht. Spätere Buchungen
            # bleiben im Korridor der ersten.
            if day_rows and active_bounds is None:
                local = as_local(p.server_time)
                name, start, end = _nearest_shift(local.hour * 60 + local.minute, day_rows)
                active_bounds = (start, end)
                if name not in shift_names:
                    shift_names.append(name)
            if active_bounds is not None:
                t = credit_start(t, model, day, active_bounds, comp_time=comp_time and p is first_in_punch)
            elif p is first_in_punch and _weekday_has_shift_pause(model, day):
                # Pause wählt die Schicht: erste Buchung rastern, nichts abschneiden.
                t = credit_start(t, model, day, (None, None), comp_time=comp_time)
        elif model is not None and p is first_in_punch and not has_shifts:
            t = credit_start(t, model, day, comp_time=comp_time)
        elif p.kind == "out" and has_shifts and active_bounds is not None:
            t = credit_end(t, model, day, active_bounds)
        elif (
            p.kind == "out"
            and has_shifts
            and active_bounds is None
            and p is last_out_punch
            and _weekday_has_shift_pause(model, day)
        ):
            t = credit_end(t, model, day, (None, None))
        elif model is not None and p is last_out_punch and not has_shifts:
            t = credit_end(t, model, day)
        if p.kind == "in":
            if open_in is None and open_break is None:
                open_in = t
                if first_in is None:
                    first_in = t
                if span_open is None:
                    span_open = t
        elif p.kind == "break_start" and open_in:
            if t > open_in:
                work += t - open_in
                segments.append((open_in, t))
            open_in = None
            open_break = t
        elif p.kind == "break_end" and open_break:
            pause += t - open_break
            open_break = None
            open_in = t
        elif p.kind == "out":
            if open_break:
                pause += t - open_break
                open_break = None
            if open_in:
                if t > open_in:
                    work += t - open_in
                    segments.append((open_in, t))
                open_in = None
            if span_open is not None:
                if t > span_open:
                    spans.append((span_open, t))
                span_open = None
            last_out = t

    day_end = _as_minute(min(now, end_utc))
    # Das vergessene Gehen gehört zum Tag des Kommens. Spätere Tage ohne eigene
    # Buchung melden es nicht noch einmal.
    forgotten_before = (
        prev_state in {"in", "break"}
        and not events
        and now >= end_utc
        and not prepared.continues_after(end_utc)
    )
    if forgotten_before:
        open_in = None
        open_break = None
        first_in = None
        span_open = None
    # Ein noch nicht begonnener Tag erbt die offene Schicht nicht. Sonst steht dort
    # 00:00 offen und die Dauer läuft von der Zukunft bis jetzt rückwärts.
    if now < start_utc and not events:
        open_in = None
        open_break = None
        first_in = None
        span_open = None
    elif open_break or open_in:
        still_open = True
        credit_tail = now < end_utc or prepared.continues_after(end_utc)
        if credit_tail:
            if open_break and day_end > open_break:
                pause += day_end - open_break
            if open_in and day_end > open_in:
                work += day_end - open_in
                segments.append((open_in, day_end))

    # Ein leerer Tag nach vergessenem Gehen bekommt keine automatische Pause abgezogen.
    settled = not still_open and not forgotten_before
    work_minutes = int(work.total_seconds() // 60)
    pause_minutes = max(int(pause.total_seconds() // 60), stamped_break_minutes(events))
    # Ohne Schichtbeginn bleibt der Tag unbeschnitten. Die Pause wählt die Schicht.
    if has_shifts and not day_rows and not shift_names and settled:
        found = pause_shift_name(model, day, first_in, last_out)
        if found:
            shift_names.append(found)
    mode = break_mode_of(model)
    use_fixed = mode == "fixed"
    full_pause = mode == "full"
    steps = [] if use_fixed else break_steps(model)
    auto_minutes = 0
    pause_cuts: list[tuple[datetime, datetime]] = []
    if auto_break and settled and use_fixed:
        # Hinterlegte Uhrzeit. Gearbeitet darin wird abgezogen, eine Stempelpause
        # außerhalb bleibt zusätzlich stehen.
        if has_shifts:
            window = fixed_break_for_day(model, day, shift_names[0] if shift_names else "") if shift_names else None
        else:
            window = fixed_break_window(model, day)
        owed = fixed_break_minutes(day, spans, stamped_break_intervals(events), window)
        if owed:
            auto_minutes = owed
            work_minutes -= owed
            pause_minutes += owed
            if window:
                pause_cuts = [(_at_clock(day, window[0]), _at_clock(day, window[1]))]
    elif auto_break and settled:
        # Gestempelte Minuten zählen auf das Fenster an. Ist die Stempelpause
        # länger, bleibt sie stehen und es wird nichts zusätzlich abgezogen.
        required = window_break_minutes(
            first_in,
            spans,
            stamped_break_intervals(events),
            work_minutes,
            last_out,
            steps,
            pause_minutes,
            full=full_pause,
        )
        if pause_minutes < required:
            auto_minutes = required - pause_minutes
            work_minutes -= auto_minutes
            pause_minutes = required
            # Keine Uhrzeit hinterlegt: die Minuten beginnen in der Mitte der Schicht.
            pause_cuts = _middle_pause_cuts(segments, auto_minutes)
    work_h = work_minutes / 60
    pause_h = pause_minutes / 60
    auto_applied = auto_minutes / 60

    soll = soll_hours(model, day)
    warnings: list[str] = []
    if still_open and now >= end_utc:
        if prepared.continues_after(end_utc):
            warnings.append("overnight")
        else:
            warnings.append("checkout_missing")
    warnings.extend(break_warning_codes(work_minutes, pause_minutes, steps, full=full_pause))
    if work_h > 10:
        warnings.append("over_10h")
    if pause_h >= 1.5:
        warnings.append("break_long")

    def fmt(dt: datetime | None) -> str | None:
        return as_local(dt).strftime("%H:%M") if dt else None

    def punch_row(p: Punch) -> dict:
        return {
            "id": p.id,
            "kind": p.kind,
            "time": as_local(_as_utc(p.server_time)).strftime("%H:%M"),
            "source": p.source,
            "device_id": p.device_id,
            "terminal_name": p.terminal_name or "",
            "voided": p.voided_at is not None,
        }

    carried_ids = {id(p) for p in carried}
    result = {
        "date": day.isoformat(),
        "first_in": fmt(first_in),
        "last_out": fmt(last_out),
        "work_hours": work_h,
        "break_hours": pause_h,
        "soll_hours": soll,
        "delta_hours": work_h - soll,
        "open": still_open,
        "warnings": warnings,
        "auto_break_minutes": int(round(auto_applied * 60)) if auto_applied else 0,
        "accepted": None,
        "absence": None,
        "calendar": None,
        "weekday": day.weekday(),
        # Neues Kommen, obwohl davor noch offen war: Die Zeiten hängen am vergessenen Gehen.
        "after_forgotten": prev_state in {"in", "break"} and bool(events) and events[0].kind == "in",
        "shift": " · ".join(shift_names) if shift_names else None,
        "punches": [punch_row(p) for p in all_in_day],
    }
    if carried or continuation:
        span = [p for p in all_in_day if id(p) not in carried_ids]
        span.extend(continuation)
        result["span_punches"] = [punch_row(p) for p in span]
    # Schule und Sonderurlaub füllen die Sollzeit wie Urlaub und Krankheit.
    # Zeitausgleich nicht: der Tag bleibt bei null Ist, das Konto fällt um die Sollzeit.
    credited = {"vacation", "sick", "school", "special_leave"}
    paid = credited | {"holiday", "company_off"}
    if calendar is not None:
        result["calendar"] = {"kind": calendar.kind, "name": calendar.name, "source": calendar.source}
    if absence is not None:
        result["absence"] = {"kind": absence.kind, "note": absence.note}
    off = (absence is not None and absence.kind in paid) or (
        calendar is not None and calendar.kind in {"holiday", "company_off"}
    )
    if off:
        result["warnings"] = []
        result["open"] = False
        if calendar is not None and calendar.kind in {"holiday", "company_off"}:
            result["soll_hours"] = 0.0
        fills = absence is not None and absence.kind in credited
        if fills:
            stamped = 0.0 if not events else float(result["work_hours"])
            if not events:
                result["break_hours"] = 0.0
                result["auto_break_minutes"] = 0
            target = float(result["soll_hours"])
            # Krankheit füllt nur die Lücke bis zur Sollzeit. Anwesenheit darüber bleibt.
            if absence is not None and absence.kind == "sick":
                result["work_hours"] = max(target, stamped)
                result["delta_hours"] = result["work_hours"] - target
            else:
                result["work_hours"] = target + stamped
                result["delta_hours"] = stamped
        elif not events:
            result["work_hours"] = 0.0
            result["break_hours"] = 0.0
            result["auto_break_minutes"] = 0
            result["delta_hours"] = 0.0
        else:
            result["delta_hours"] = result["work_hours"] - result["soll_hours"]
    today = as_local(now).date()
    if day > today:
        # Zukünftige Tage tragen kein Saldo, außer Zeitausgleich: der zieht die Sollzeit ab.
        if not (absence is not None and getattr(absence, "kind", None) == "comp_time"):
            result["delta_hours"] = 0.0
        result["warnings"] = []
    if (
        result["soll_hours"] > 0
        and not events
        and (prev_state == "away" or forgotten_before)
        and not off
        and day < today
        and not (absence is not None and absence.kind == "comp_time")
    ):
        result["warnings"] = [*result["warnings"], "missing_day"]
    if keep_intervals:
        credited = segments
        if result["auto_break_minutes"] and pause_cuts:
            credited = _subtract_intervals(segments, pause_cuts)
        result["_work_intervals"] = credited
    return result


def _middle_pause_cuts(
    segments: list[tuple[datetime, datetime]],
    minutes: int,
) -> list[tuple[datetime, datetime]]:
    """Automatische Pause beginnt in der Mitte zwischen Kommen und Gehen.

    22:00 bis 06:00 und 30 Minuten ergeben 02:00 bis 02:30. Liegt dort schon eine
    gestempelte Lücke, laufen die Minuten in die anschließende Arbeitszeit.
    """
    if minutes <= 0 or not segments:
        return []
    ordered = sorted(segments)
    span_start = ordered[0][0]
    span_end = ordered[-1][1]
    if span_end <= span_start:
        return []
    mid = span_start + (span_end - span_start) / 2
    remaining = timedelta(minutes=minutes)
    cuts: list[tuple[datetime, datetime]] = []
    for start, end in ordered:
        if remaining <= timedelta(0):
            break
        if end <= mid:
            continue
        slot = max(start, mid)
        length = min(end - slot, remaining)
        if length > timedelta(0):
            cuts.append((slot, slot + length))
            remaining -= length
    for start, end in reversed(ordered):
        if remaining <= timedelta(0):
            break
        if start >= mid:
            continue
        edge = min(end, mid)
        length = min(edge - start, remaining)
        if length > timedelta(0):
            cuts.append((edge - length, edge))
            remaining -= length
    return cuts


def _subtract_intervals(
    segments: list[tuple[datetime, datetime]],
    cuts: list[tuple[datetime, datetime]],
) -> list[tuple[datetime, datetime]]:
    result = list(segments)
    for cut_start, cut_end in cuts:
        nxt: list[tuple[datetime, datetime]] = []
        for start, end in result:
            if cut_end <= start or cut_start >= end or cut_end <= cut_start:
                nxt.append((start, end))
                continue
            if cut_start > start:
                nxt.append((start, cut_start))
            if cut_end < end:
                nxt.append((cut_end, end))
        result = nxt
    return result


def day_work_intervals(
    punches: list[Punch] | PunchIndex,
    day: date,
    model: WorkModel | None,
    now: datetime | None = None,
    absence=None,
    auto_break: bool = False,
) -> list[tuple[datetime, datetime]]:
    """Arbeitsintervalle wie die Tagesrechnung, inklusive Pause.

    Raster und Schichtkorridor gelten mit. Eine feste Pause bleibt an ihrer
    Uhrzeit. Die automatische Pause beginnt in der Mitte der Schicht.
    """
    result = summarize_day(
        punches,
        day,
        model,
        now=now,
        absence=absence,
        auto_break=auto_break,
        keep_intervals=True,
    )
    return list(result.get("_work_intervals") or [])
