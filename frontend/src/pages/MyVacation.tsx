import { FormEvent, useCallback, useEffect, useState } from "react";
import { api, type MyVacation as MyVacationData, type VacationRequest } from "../api";
import ConfirmDialog from "../components/ConfirmDialog";
import LoadingNote from "../components/LoadingNote";
import { formatDateRange, formatDays, isoDate } from "../labels";
import { VACATION_EVENT } from "../live";

const STATUS: Record<VacationRequest["status"], { label: string; tone: string }> = {
  open: { label: "Offen", tone: "bg-present/10 text-present" },
  approved: { label: "Genehmigt", tone: "bg-ok/10 text-ok" },
  rejected: { label: "Abgelehnt", tone: "bg-danger/10 text-danger" },
  withdrawn: { label: "Zurückgezogen", tone: "bg-bg text-muted" },
};

export default function MyVacation() {
  const [data, setData] = useState<MyVacationData | null>(null);
  const [start, setStart] = useState("");
  const [end, setEnd] = useState("");
  const [note, setNote] = useState("");
  const [preview, setPreview] = useState<{ days: number; year: number; remaining_after: number | null } | null>(null);
  const [msg, setMsg] = useState("");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const [withdraw, setWithdraw] = useState<VacationRequest | null>(null);

  const load = useCallback(async () => {
    setData(await api.myVacation());
  }, []);

  useEffect(() => {
    void load().catch(() => setError("Urlaub konnte nicht geladen werden."));
  }, [load]);

  useEffect(() => {
    setPreview(null);
    if (!start || !end || end < start) return;
    let cancel = false;
    void api
      .vacationPreview(start, end)
      .then((r) => {
        if (!cancel) setPreview(r);
      })
      .catch(() => undefined);
    return () => {
      cancel = true;
    };
  }, [start, end]);

  async function onSubmit(e: FormEvent) {
    e.preventDefault();
    setMsg("");
    setError("");
    setBusy(true);
    try {
      await api.requestVacation({ start, end, note });
      setStart("");
      setEnd("");
      setNote("");
      setMsg("Antrag gesendet. Das Ergebnis steht hier, sobald entschieden ist.");
      window.dispatchEvent(new Event(VACATION_EVENT));
      await load();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Antrag konnte nicht gesendet werden.");
    } finally {
      setBusy(false);
    }
  }

  async function onWithdraw() {
    if (!withdraw) return;
    setBusy(true);
    setError("");
    setMsg("");
    try {
      await api.withdrawVacation(withdraw.id);
      setMsg("Antrag zurückgezogen.");
      window.dispatchEvent(new Event(VACATION_EVENT));
    } catch (err) {
      setError(err instanceof Error ? err.message : "Zurückziehen hat nicht geklappt.");
    } finally {
      setWithdraw(null);
      setBusy(false);
      await load().catch(() => undefined);
    }
  }

  const field = "mt-1 h-11 w-full rounded-lg border border-line bg-bg px-3 text-ink";
  const reversed = Boolean(start && end && end < start);

  return (
    <div className="pt-2 md:max-w-2xl">
      <h1 className="text-xl font-medium">Mein Urlaub</h1>
      {!data ? (
        error ? (
          <p className="mt-4 text-sm text-danger">{error}</p>
        ) : (
          <LoadingNote className="mt-4" />
        )
      ) : (
        <>
          <section className="mt-4 rounded-2xl border border-line bg-card p-4">
            {data.remaining === null ? (
              <p className="text-sm text-muted">
                Für dich ist kein Jahresurlaub hinterlegt. Die Personalabteilung kann ihn eintragen.
              </p>
            ) : (
              <>
                <p className={`text-3xl font-medium ${data.remaining < 0 ? "text-danger" : "text-present"}`}>
                  {formatDays(data.remaining)}
                </p>
                <p className="text-sm text-muted">übrig in {data.year}</p>
                <dl className="mt-4 grid grid-cols-3 gap-3 border-t border-line pt-3 text-sm">
                  <div>
                    <dt className="text-muted">Anspruch</dt>
                    <dd className="font-medium">{formatDays(data.allowance ?? 0)}</dd>
                  </div>
                  <div>
                    <dt className="text-muted">Genommen</dt>
                    <dd className="font-medium">{formatDays(data.taken)}</dd>
                  </div>
                  <div>
                    <dt className="text-muted">Geplant</dt>
                    <dd className="font-medium">{formatDays(data.planned)}</dd>
                  </div>
                </dl>
              </>
            )}
          </section>

          <form onSubmit={onSubmit} className="mt-3 space-y-3 rounded-2xl border border-line bg-card p-4">
            <h2 className="font-medium">Urlaub beantragen</h2>
            <div className="grid grid-cols-2 gap-3">
              <label className="block min-w-0 text-sm text-muted">
                Erster Tag
                <input
                  type="date"
                  required
                  min={isoDate()}
                  value={start}
                  onChange={(e) => {
                    setStart(e.target.value);
                    if (!end || end < e.target.value) setEnd(e.target.value);
                  }}
                  className={field}
                />
              </label>
              <label className="block min-w-0 text-sm text-muted">
                Letzter Tag
                <input
                  type="date"
                  required
                  min={start || isoDate()}
                  value={end}
                  onChange={(e) => setEnd(e.target.value)}
                  className={field}
                />
              </label>
            </div>
            <label className="block text-sm text-muted">
              Notiz (optional)
              <input value={note} maxLength={300} onChange={(e) => setNote(e.target.value)} className={field} />
            </label>
            <p className="min-h-5 text-sm" role="status">
              {reversed ? (
                <span className="text-danger">Der letzte Tag liegt vor dem ersten.</span>
              ) : preview ? (
                preview.days === 0 ? (
                  <span className="text-danger">In diesem Zeitraum liegt kein Arbeitstag.</span>
                ) : (
                  <>
                    {formatDays(preview.days)} Urlaub
                    {preview.remaining_after !== null ? (
                      <span className={preview.remaining_after < 0 ? "text-danger" : "text-muted"}>
                        {preview.remaining_after < 0
                          ? `, ${formatDays(-preview.remaining_after)} mehr als in ${preview.year} übrig`
                          : `, danach ${formatDays(preview.remaining_after)} übrig in ${preview.year}`}
                      </span>
                    ) : null}
                  </>
                )
              ) : null}
            </p>
            <button
              type="submit"
              disabled={busy || reversed || preview?.days === 0}
              className="w-full rounded-xl bg-primary py-2.5 text-white disabled:opacity-60"
            >
              {busy ? "Senden …" : "Antrag senden"}
            </button>
            {msg ? <p className="text-sm text-ok">{msg}</p> : null}
            {error ? (
              <p className="text-sm text-danger" role="alert">
                {error}
              </p>
            ) : null}
          </form>

          {data.requests.length ? (
            <section className="mt-6">
              <h2 className="font-medium">Anträge</h2>
              <ul className="mt-2 space-y-2">
                {data.requests.map((row) => (
                  <li key={row.id} className="rounded-2xl border border-line bg-card px-4 py-3">
                    <div className="flex items-start justify-between gap-3">
                      <div className="min-w-0">
                        <p className="font-medium">{formatDateRange(row.start, row.end)}</p>
                        <p className="text-sm text-muted">
                          {formatDays(row.days)}
                          {row.note ? ` · ${row.note}` : ""}
                        </p>
                        {row.status === "rejected" && row.decision_note ? (
                          <p className="mt-1 text-sm">Grund: {row.decision_note}</p>
                        ) : null}
                      </div>
                      <span className={`shrink-0 rounded-full px-2.5 py-0.5 text-xs font-medium ${STATUS[row.status].tone}`}>
                        {STATUS[row.status].label}
                      </span>
                    </div>
                    {row.status === "open" ? (
                      <button
                        type="button"
                        className="mt-2 rounded-lg border border-line px-3 py-1.5 text-sm"
                        onClick={() => setWithdraw(row)}
                      >
                        Zurückziehen
                      </button>
                    ) : null}
                  </li>
                ))}
              </ul>
            </section>
          ) : null}

          {data.upcoming.length ? (
            <section className="mt-6">
              <h2 className="font-medium">Eingetragener Urlaub</h2>
              <ul className="mt-2 divide-y divide-line rounded-2xl border border-line bg-card px-4 text-sm">
                {data.upcoming.map((block) => (
                  <li key={block.start} className="flex justify-between gap-3 py-3">
                    <span>{formatDateRange(block.start, block.end)}</span>
                    <span className="text-muted">{formatDays(block.days)}</span>
                  </li>
                ))}
              </ul>
            </section>
          ) : null}
        </>
      )}
      {withdraw ? (
        <ConfirmDialog
          title="Antrag zurückziehen?"
          body={formatDateRange(withdraw.start, withdraw.end)}
          confirmLabel="Zurückziehen"
          cancelLabel="Abbrechen"
          busy={busy}
          onCancel={() => setWithdraw(null)}
          onConfirm={() => void onWithdraw()}
        />
      ) : null}
    </div>
  );
}
