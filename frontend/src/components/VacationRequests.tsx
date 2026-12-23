import { useCallback, useEffect, useState } from "react";
import { api, type VacationRequestRow } from "../api";
import { useClosedMonth } from "../closedMonth";
import { formatDateRange, formatDays } from "../labels";
import { VACATION_EVENT } from "../live";
import ConfirmDialog from "./ConfirmDialog";
import LoadingNote from "./LoadingNote";

/** Offene Urlaubsanträge entscheiden. Ohne Anträge bleibt `quiet` unsichtbar. */
export default function VacationRequests({ quiet = false, onApproved }: { quiet?: boolean; onApproved?: () => void }) {
  const [rows, setRows] = useState<VacationRequestRow[] | null>(null);
  const [reject, setReject] = useState<VacationRequestRow | null>(null);
  const [reason, setReason] = useState("");
  const [busy, setBusy] = useState<number | null>(null);
  const [msg, setMsg] = useState("");
  const [error, setError] = useState("");
  const closed = useClosedMonth();

  const load = useCallback(async () => {
    setRows(await api.vacationRequests());
  }, []);

  useEffect(() => {
    void load().catch(() => setError("Anträge konnten nicht geladen werden."));
  }, [load]);

  async function settled(text: string) {
    setMsg(text);
    window.dispatchEvent(new Event(VACATION_EVENT));
    await load();
  }

  async function approve(row: VacationRequestRow) {
    setMsg("");
    setError("");
    setBusy(row.id);
    await closed.attempt(async (confirmClosed) => {
      await api.approveVacation(row.id, confirmClosed);
      await settled(`Urlaub für ${row.display_name} eingetragen.`);
      onApproved?.();
    }, setError);
    setBusy(null);
  }

  async function onReject() {
    if (!reject) return;
    setMsg("");
    setError("");
    setBusy(reject.id);
    try {
      await api.rejectVacation(reject.id, reason.trim());
      await settled(`Antrag von ${reject.display_name} abgelehnt.`);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Ablehnen hat nicht geklappt.");
    } finally {
      setReject(null);
      setReason("");
      setBusy(null);
    }
  }

  if (!rows) {
    if (error) return <p className="mt-3 text-sm text-danger">{error}</p>;
    return quiet ? null : <LoadingNote className="mt-4" />;
  }

  return (
    <>
      {msg ? (
        <p className="mt-3 text-sm text-ok" role="status">
          {msg}
        </p>
      ) : null}
      {error ? (
        <p className="mt-3 text-sm text-danger" role="alert">
          {error}
        </p>
      ) : null}
      {rows.length ? (
        <section className="mt-4">
          {quiet ? <h2 className="font-medium">Offene Anträge ({rows.length})</h2> : null}
          <ul className="mt-2 grid gap-3 md:grid-cols-2 xl:grid-cols-3">
            {rows.map((row) => (
              <li key={row.id} className="flex flex-col rounded-2xl border border-line bg-card p-4">
                <p className="font-medium">{row.display_name}</p>
                <p className="text-sm">
                  {formatDateRange(row.start, row.end)} · {formatDays(row.days)}
                </p>
                {row.note ? <p className="mt-1 text-sm text-muted">„{row.note}“</p> : null}
                <p className={`mt-1 text-sm ${(row.remaining_after ?? 0) < 0 ? "text-danger" : "text-muted"}`}>
                  {row.remaining_after === null
                    ? "Kein Jahresurlaub hinterlegt"
                    : row.remaining_after < 0
                      ? `${formatDays(-row.remaining_after)} mehr als in ${row.remaining_year} übrig`
                      : `Danach ${formatDays(row.remaining_after)} übrig in ${row.remaining_year}`}
                </p>
                {row.away.length ? (
                  <p className="mt-1 text-sm text-muted">Auch abwesend: {row.away.join(", ")}</p>
                ) : null}
                <div className="mt-auto flex gap-2 pt-3">
                  {row.own ? (
                    <p className="text-sm text-muted">Über den eigenen Antrag entscheidet jemand anderes.</p>
                  ) : (
                    <>
                      <button
                        type="button"
                        disabled={busy !== null}
                        onClick={() => {
                          setReason("");
                          setReject(row);
                        }}
                        className="flex-1 rounded-xl border border-line py-2 text-sm disabled:opacity-60"
                      >
                        Ablehnen
                      </button>
                      <button
                        type="button"
                        disabled={busy !== null}
                        onClick={() => void approve(row)}
                        className="flex-1 rounded-xl bg-primary py-2 text-sm text-white disabled:opacity-60"
                      >
                        {busy === row.id ? "…" : "Genehmigen"}
                      </button>
                    </>
                  )}
                </div>
              </li>
            ))}
          </ul>
        </section>
      ) : quiet ? null : (
        <p className="mt-6 text-sm text-muted">Keine offenen Anträge.</p>
      )}
      {reject ? (
        <ConfirmDialog
          title={`Antrag von ${reject.display_name} ablehnen?`}
          confirmLabel="Ablehnen"
          cancelLabel="Abbrechen"
          danger
          busy={busy !== null}
          confirmDisabled={reason.trim().length < 3}
          onCancel={() => setReject(null)}
          onConfirm={() => void onReject()}
          body={
            <label className="block">
              Grund, sichtbar für {reject.display_name}
              <input
                autoFocus
                value={reason}
                maxLength={300}
                onChange={(e) => setReason(e.target.value)}
                className="mt-1 h-11 w-full rounded-lg border border-line bg-bg px-3 text-ink"
              />
            </label>
          }
        />
      ) : null}
      {closed.dialog}
    </>
  );
}
