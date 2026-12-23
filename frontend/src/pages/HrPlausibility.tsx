import { Link, useNavigate, useSearchParams } from "react-router-dom";
import { FormEvent, useCallback, useEffect, useState } from "react";
import { api, type Department, type PlausibilityDay } from "../api";
import { useClosedMonth } from "../closedMonth";
import InactiveToggle from "../components/InactiveToggle";
import LoadingNote from "../components/LoadingNote";
import SearchField, { matchesQuery, searchHitClass, searchHitId, useSearchCursor } from "../components/SearchField";
import { formatDayLabel, warnLabel } from "../labels";
import { rememberMonth, sessionMonth } from "../reportPeriod";

/** Fehlendes Gehen gleich hier nachtragen, ohne den Tag zu öffnen. */
function MissingOut({ userId, day, onSaved }: { userId: number; day: PlausibilityDay; onSaved: () => Promise<void> }) {
  const [time, setTime] = useState("");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const closed = useClosedMonth();

  async function onSubmit(e: FormEvent) {
    e.preventDefault();
    setError("");
    if (day.first_in && time <= day.first_in) {
      setError("Liegt vor dem Kommen. Für eine Nachtschicht bitte den Tag öffnen.");
      return;
    }
    setBusy(true);
    await closed.attempt(async (confirmClosed) => {
      await api.correct(userId, {
        kind: "out",
        local_time: `${day.date}T${time}:00`,
        reason: "Gehen in der Prüfung nachgetragen",
        confirm_closed: confirmClosed,
      });
      await onSaved();
    }, setError);
    setBusy(false);
  }

  return (
    <>
      <form onSubmit={onSubmit} className="mt-2 flex flex-wrap items-center gap-2 text-sm">
        <label className="flex items-center gap-2">
          {day.first_in ? <span className="text-muted">Kommen {day.first_in}</span> : null}
          Gehen
          <input
            type="time"
            required
            value={time}
            onChange={(e) => setTime(e.target.value)}
            className="h-9 w-28 rounded-lg border border-line bg-bg px-2 text-ink"
          />
        </label>
        <button type="submit" disabled={busy || !time} className="h-9 rounded-lg bg-primary px-3 text-white disabled:opacity-60">
          {busy ? "…" : "Nachtragen"}
        </button>
      </form>
      {error ? (
        <p className="mt-1 text-sm text-danger" role="alert">
          {error}
        </p>
      ) : null}
      {closed.dialog}
    </>
  );
}

export default function HrPlausibility() {
  const navigate = useNavigate();
  const [params, setParams] = useSearchParams();
  const month = params.get("month") || sessionMonth();
  const userFilter = params.get("user");
  const deptFilter = params.get("dept") || "";
  const showInactive = params.get("inaktive") === "1";
  const [departments, setDepartments] = useState<Department[]>([]);
  const [people, setPeople] = useState<
    Awaited<ReturnType<typeof api.plausibility>>["people"]
  >([]);
  const [loading, setLoading] = useState(true);
  const [query, setQuery] = useState("");

  function setFilter(nextMonth: string, nextDept: string, inactive = showInactive) {
    const nextParams: Record<string, string> = { month: nextMonth };
    if (userFilter) nextParams.user = userFilter;
    if (nextDept) nextParams.dept = nextDept;
    if (inactive) nextParams.inaktive = "1";
    setParams(nextParams);
  }

  useEffect(() => {
    api.departments().then(setDepartments).catch(() => setDepartments([]));
  }, []);

  useEffect(() => {
    rememberMonth(month);
    if (!params.get("month")) {
      const next: Record<string, string> = { month };
      if (userFilter) next.user = userFilter;
      if (deptFilter) next.dept = deptFilter;
      if (showInactive) next.inaktive = "1";
      setParams(next, { replace: true });
    }
  }, [deptFilter, month, params, setParams, showInactive, userFilter]);

  useEffect(() => {
    let cancel = false;
    setLoading(true);
    api
      .plausibility(month)
      .then((r) => {
        if (!cancel) setPeople(r.people);
      })
      .finally(() => {
        if (!cancel) setLoading(false);
      });
    return () => {
      cancel = true;
    };
  }, [month]);

  const reload = useCallback(async () => {
    setPeople((await api.plausibility(month)).people);
  }, [month]);

  const visible = people.filter((p) => {
    if (userFilter && String(p.user.id) !== userFilter) return false;
    if (!showInactive && !p.user.active && String(p.user.id) !== userFilter) return false;
    if (deptFilter === "none" && p.user.department_id) return false;
    if (deptFilter && deptFilter !== "none" && String(p.user.department_id) !== deptFilter) return false;
    return matchesQuery(query, [p.user.display_name, p.user.username, p.user.department_name, p.model_name]);
  });
  const listId = "plausibility-list";
  const [activeIndex, setActiveIndex] = useSearchCursor(
    `${query}|${deptFilter}|${showInactive ? "1" : "0"}|${month}|${visible.map((person) => person.user.id).join(",")}`,
  );
  const filteredName = visible[0]?.user.display_name;

  function openPerson(index: number) {
    const person = visible[index];
    if (!person) return;
    navigate(`/personal/${person.user.id}?from=pruefung&month=${month}`);
  }

  return (
    <div className="pt-2">
      <div className="sticky top-[env(safe-area-inset-top)] z-10 flex flex-wrap items-center justify-between gap-3 border-b border-line bg-bg py-2 print:static">
        <h1 className="text-xl font-medium">Prüfung</h1>
        <div className="flex flex-wrap items-center gap-2">
          <SearchField
            value={query}
            onChange={setQuery}
            onClear={() => setQuery("")}
            placeholder="Person suchen"
            listId={listId}
            resultCount={loading ? 0 : visible.length}
            activeIndex={activeIndex}
            onActiveIndexChange={setActiveIndex}
            onPickResult={openPerson}
          />
          {departments.length > 0 || deptFilter ? (
            <select
              aria-label="Abteilung"
              className="filter-compact shrink-0 rounded-lg border border-line bg-card px-2 py-1 text-sm"
              value={deptFilter}
              onChange={(e) => setFilter(month, e.target.value)}
            >
              <option value="">Alle Abteilungen</option>
              {departments.map((d) => (
                <option key={d.id} value={d.id}>
                  {d.name}
                </option>
              ))}
              <option value="none">Ohne Abteilung</option>
            </select>
          ) : null}
          <input
            type="month"
            aria-label="Monat"
            value={month}
            onChange={(e) => setFilter(e.target.value, deptFilter)}
            className="month-compact shrink-0 rounded-lg border border-line bg-card px-2 py-1 text-sm"
          />
          <InactiveToggle checked={showInactive} onChange={(next) => setFilter(month, deptFilter, next)} />
        </div>
      </div>
      {userFilter ? (
        <p className="mt-2 text-sm">
          {filteredName ? `Nur ${filteredName}.` : "Nur diese Person."}{" "}
          <Link
            to={`/pruefung?month=${month}${deptFilter ? `&dept=${deptFilter}` : ""}${showInactive ? "&inaktive=1" : ""}`}
            className="text-present"
          >
            Alle anzeigen
          </Link>
        </p>
      ) : null}
      {loading ? (
        <LoadingNote />
      ) : visible.length === 0 ? (
        <p className="mt-8 text-sm text-muted">
          {userFilter
            ? "Keine Auffälligkeiten für diese Person in diesem Monat."
            : query.trim() || deptFilter
              ? "Keine Auffälligkeiten in dieser Auswahl."
              : "Keine Auffälligkeiten in diesem Monat."}
        </p>
      ) : (
        <ul id={listId} className="mt-4 grid gap-3 md:grid-cols-2 xl:grid-cols-3">
          {visible.map((p, hit) => (
            <li
              key={p.user.id}
              id={searchHitId(listId, hit)}
              data-search-hit={searchHitId(listId, hit)}
              className={`overflow-hidden rounded-2xl border border-danger/25 bg-card ${searchHitClass((query.trim() !== "" || activeIndex > 0) && hit === activeIndex)}`}
            >
              <div className="flex items-start justify-between gap-3 border-b border-line px-4 py-3">
                <div className="min-w-0">
                  <Link
                    to={`/personal/${p.user.id}?from=pruefung&month=${month}`}
                    className="block truncate font-medium"
                  >
                    {p.user.display_name}
                  </Link>
                  <p className="mt-0.5 text-xs text-muted">
                    {[p.user.department_name, p.model_name ?? "ohne Modell"].filter(Boolean).join(" · ")}
                  </p>
                </div>
                <p className="shrink-0 rounded-full bg-danger/10 px-2.5 py-1 text-sm font-medium text-danger">
                  {p.days_with_issues} {p.days_with_issues === 1 ? "Tag" : "Tage"}
                </p>
              </div>
              <ul className="divide-y divide-line">
                {p.days.map((d) => (
                  <li key={d.date} className="px-4 py-2.5">
                    <Link
                      className="flex items-baseline justify-between gap-3 text-sm"
                      to={`/personal/${p.user.id}/tag/${d.date}?from=pruefung&month=${month}`}
                    >
                      <span className="shrink-0 font-medium text-present">{formatDayLabel(d.date, "short")}</span>
                      <span className="text-right">{d.warnings.map(warnLabel).join(", ")}</span>
                    </Link>
                    {d.follow_up ? (
                      <p className="mt-1 text-sm text-muted">
                        Verfälscht auch {formatDayLabel(d.follow_up, "short")}, bis das Gehen nachgetragen ist.
                      </p>
                    ) : null}
                    {d.warnings.includes("checkout_missing") ? (
                      <MissingOut userId={p.user.id} day={d} onSaved={reload} />
                    ) : null}
                  </li>
                ))}
              </ul>
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}
