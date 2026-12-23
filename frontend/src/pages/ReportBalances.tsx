import { useEffect, useState } from "react";
import { Link, useSearchParams } from "react-router-dom";
import { api, type MonthBalanceRow, type User } from "../api";
import PersonFilter from "../components/PersonFilter";
import InactiveToggle from "../components/InactiveToggle";
import LoadingNote from "../components/LoadingNote";
import ReportToolbar, { ExportButtons } from "../components/ReportToolbar";
import { signedHours } from "../labels";
import { defaultStichtag, effectiveUserIds, formatDeDate, monthLabel, parseUserIds, rememberMonth, sessionMonth, visibleUsers } from "../reportPeriod";

export default function ReportBalances() {
  const [params, setParams] = useSearchParams();
  const month = params.get("month") || sessionMonth();
  const asOf = params.get("as_of") || defaultStichtag(month);
  const userIdsKey = params.get("user_ids");
  const selectedIds = parseUserIds(userIdsKey);
  const showInactive = params.get("inaktive") === "1";
  const [users, setUsers] = useState<User[] | null>(null);
  const shownUsers = visibleUsers(users ?? [], showInactive);
  const effectiveIds = effectiveUserIds(users, showInactive, selectedIds);
  const [people, setPeople] = useState<MonthBalanceRow[]>([]);
  const [note, setNote] = useState("");
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    api.users().then(setUsers).catch((err: Error) => setError(err.message));
  }, []);

  useEffect(() => {
    rememberMonth(month);
    if (!params.get("month") || !params.get("as_of")) {
      const next: Record<string, string> = { month, as_of: asOf };
      if (userIdsKey !== null) next.user_ids = userIdsKey;
      if (showInactive) next.inaktive = "1";
      setParams(next, { replace: true });
    }
  }, [asOf, month, params, setParams, showInactive, userIdsKey]);

  useEffect(() => {
    if (selectedIds === null && !showInactive && users === null) return;
    let cancel = false;
    setLoading(true);
    api
      .monthBalances(month, asOf, effectiveIds)
      .then((r) => {
        if (cancel) return;
        setPeople(r.people);
        setNote(r.note);
        setError("");
      })
      .catch((err: Error) => {
        if (!cancel) setError(err.message);
      })
      .finally(() => {
        if (!cancel) setLoading(false);
      });
    return () => {
      cancel = true;
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [asOf, month, userIdsKey, showInactive, users]);

  function setFilter(nextMonth: string, nextAsOf: string, ids: number[] | null, inactive = showInactive) {
    const query: Record<string, string> = { month: nextMonth, as_of: nextAsOf };
    if (ids !== null) query.user_ids = ids.join(",");
    if (inactive) query.inaktive = "1";
    setParams(query);
  }

  return (
    <div className="pt-2">
      <Link to="/auswertungen" className="text-sm text-muted">
        ← Auswertungen
      </Link>
      <ReportToolbar
        title="Monatssalden"
        actions={
          <ExportButtons
            onCsv={() => void api.downloadMonthBalancesCsv(month, asOf, effectiveIds)}
            onPdf={() => void api.downloadMonthBalancesPdf(month, asOf, effectiveIds)}
          />
        }
      >
        <input
          type="month"
          aria-label="Monat"
          value={month}
          onChange={(e) => setFilter(e.target.value, defaultStichtag(e.target.value), selectedIds)}
          className="month-compact shrink-0 rounded-lg border border-line bg-card px-2 py-1 text-sm"
        />
        <label className="flex shrink-0 items-center gap-2 text-sm">
          <span className="whitespace-nowrap text-muted">Stichtag</span>
          <input
            type="date"
            value={asOf}
            onChange={(e) => setFilter(month, e.target.value, selectedIds)}
            className="date-compact shrink-0 rounded-lg border border-line bg-card px-2 py-1 text-sm"
          />
        </label>
        <PersonFilter users={shownUsers} selectedIds={selectedIds} onChange={(ids) => setFilter(month, asOf, ids)} />
        <InactiveToggle checked={showInactive} onChange={(next) => setFilter(month, asOf, selectedIds, next)} />
      </ReportToolbar>
      <p className="mt-2 text-sm text-muted">
        Stand {formatDeDate(asOf)} · {monthLabel(month)}. Zeitkonto bis zum früheren von Stichtag und heute. {note}
      </p>
      {error ? <p className="mt-3 text-sm text-danger">{error}</p> : null}
      {loading ? (
        <LoadingNote />
      ) : (
        <>
      <ul className="mt-4 space-y-2 md:hidden">
        {people.map((row) => (
          <li key={row.user_id} className="rounded-2xl border border-line bg-card px-4 py-3">
            <Link to={`/personal/${row.user_id}?month=${month}`} className="font-medium text-present">
              {row.display_name}
            </Link>
            <p className="mt-1 text-sm tabular-nums">
              Zeitkonto {signedHours(row.flex_prev)} / {signedHours(row.flex_month)} / {signedHours(row.flex_total)}
            </p>
            <p className="text-xs text-muted">
              Urlaub {row.vacation_prev} / {row.vacation_month} / {row.vacation_total} / inkl. Zukunft{" "}
              {row.vacation_future}
            </p>
            <p className="text-xs text-muted">
              Krankheit {row.sick_prev} / {row.sick_month} / {row.sick_total}
            </p>
          </li>
        ))}
      </ul>
      <div className="mt-4 hidden overflow-x-auto rounded-2xl border border-line md:block">
        <table className="w-full min-w-[58rem] text-left text-sm">
          <thead className="bg-card text-xs uppercase tracking-wider text-muted">
            <tr>
              <th className="px-4 py-3 font-medium" rowSpan={2}>
                Name
              </th>
              <th className="px-4 py-3 text-center font-medium" colSpan={3}>
                Zeitkonto
              </th>
              <th className="px-4 py-3 text-center font-medium" colSpan={4}>
                Urlaub
              </th>
              <th className="px-4 py-3 text-center font-medium" colSpan={3}>
                Krankheit
              </th>
            </tr>
            <tr>
              <th className="px-3 py-2 font-medium text-right">Vormonat</th>
              <th className="px-3 py-2 font-medium text-right">Monat</th>
              <th className="px-3 py-2 font-medium text-right">Gesamt</th>
              <th className="px-3 py-2 font-medium text-right">Vormonat</th>
              <th className="px-3 py-2 font-medium text-right">Aktuell</th>
              <th className="px-3 py-2 font-medium text-right">Gesamt</th>
              <th className="px-3 py-2 font-medium text-right">inkl. Zukunft</th>
              <th className="px-3 py-2 font-medium text-right">Vormonat</th>
              <th className="px-3 py-2 font-medium text-right">Aktuell</th>
              <th className="px-3 py-2 font-medium text-right">Gesamt</th>
            </tr>
          </thead>
          <tbody>
            {people.map((row) => (
              <tr key={row.user_id} className="border-t border-line bg-card">
                <td className="px-4 py-2.5">
                  <Link to={`/personal/${row.user_id}?month=${month}`} className="font-medium text-present">
                    {row.display_name}
                  </Link>
                </td>
                <td className="px-3 py-2.5 text-right tabular-nums">{signedHours(row.flex_prev)}</td>
                <td className="px-3 py-2.5 text-right tabular-nums">{signedHours(row.flex_month)}</td>
                <td className="px-3 py-2.5 text-right tabular-nums">{signedHours(row.flex_total)}</td>
                <td className="px-3 py-2.5 text-right tabular-nums">{row.vacation_prev}</td>
                <td className="px-3 py-2.5 text-right tabular-nums">{row.vacation_month}</td>
                <td className="px-3 py-2.5 text-right tabular-nums">{row.vacation_total}</td>
                <td className="px-3 py-2.5 text-right tabular-nums">{row.vacation_future}</td>
                <td className="px-3 py-2.5 text-right tabular-nums">{row.sick_prev}</td>
                <td className="px-3 py-2.5 text-right tabular-nums">{row.sick_month}</td>
                <td className="px-3 py-2.5 text-right tabular-nums">{row.sick_total}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
        </>
      )}
    </div>
  );
}
