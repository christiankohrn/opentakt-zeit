import { FormEvent, useEffect, useState } from "react";
import { Link, useNavigate, useSearchParams } from "react-router-dom";
import { api, type Department, type FlexBalance, type User, type WorkModel } from "../api";
import { useAuth } from "../auth";
import FieldError from "../components/FieldError";
import LedgerHint from "../components/LedgerHint";
import LoadingNote from "../components/LoadingNote";
import InactiveToggle from "../components/InactiveToggle";
import MonthStepper from "../components/MonthStepper";
import SearchField, { matchesQuery, searchHitClass, searchHitId, useSearchCursor } from "../components/SearchField";
import PasswordField from "../components/PasswordField";
import UnsavedChangesDialog from "../components/UnsavedChangesDialog";
import ConfirmDialog from "../components/ConfirmDialog";
import { hoursTone, isoDate, signedHours } from "../labels";
import { generatePassword } from "../password";
import { useUnsavedGuard } from "../unsaved";
import { rememberMonth, sessionMonth } from "../reportPeriod";
import { firstUserFieldError, inputClass, validateUserAccount, type UserFieldErrors } from "../userForm";

type UserForm = {
  username: string;
  first_name: string;
  last_name: string;
  email: string;
  password: string;
  role: string;
  work_model_id: string;
  department_id: string;
  transponder_id: string;
  web_login: boolean;
  hired_on: string;
  left_on: string;
  birthday: string;
  vacation_days_year: string;
  send_access_mail: boolean;
};

function emptyUserForm(workModelId: string): UserForm {
  return {
    username: "",
    first_name: "",
    last_name: "",
    email: "",
    password: "",
    role: "employee",
    work_model_id: workModelId,
    department_id: "",
    transponder_id: "",
    web_login: true,
    hired_on: isoDate(),
    left_on: "",
    birthday: "",
    vacation_days_year: "",
    send_access_mail: true,
  };
}

function SecurityBadges({ u, compact = false }: { u: User; compact?: boolean }) {
  const totp = Boolean(u.totp_enabled);
  const keys = u.passkey_count ?? 0;
  if (!totp && keys === 0) {
    return <span className="text-muted">{compact ? "keine 2FA" : "—"}</span>;
  }
  return (
    <span className="inline-flex flex-wrap gap-1">
      {totp ? (
        <span className="rounded border border-present px-1.5 py-0.5 text-xs text-present">2FA</span>
      ) : null}
      {keys > 0 ? (
        <span className="rounded border border-ok px-1.5 py-0.5 text-xs text-ok">
          {keys > 1 ? `${keys} Passkeys` : "Passkey"}
        </span>
      ) : null}
    </span>
  );
}

export default function HrUsers() {
  const { user: me } = useAuth();
  const isAdmin = me?.role === "admin";
  const canManage = me?.role === "hr" || me?.role === "admin";
  const navigate = useNavigate();
  const [params, setParams] = useSearchParams();
  const month = params.get("month") || sessionMonth();
  const deptFilter = params.get("dept") || "";
  const showInactive = params.get("inaktive") === "1";
  const [users, setUsers] = useState<User[]>([]);
  const [models, setModels] = useState<WorkModel[]>([]);
  const [departments, setDepartments] = useState<Department[]>([]);
  const [balances, setBalances] = useState<Record<number, FlexBalance>>({});
  const [open, setOpen] = useState(false);
  const [closeConfirm, setCloseConfirm] = useState(false);
  const [noMailConfirm, setNoMailConfirm] = useState(false);
  const [form, setForm] = useState<UserForm>(() => emptyUserForm(""));
  const [fieldErrors, setFieldErrors] = useState<UserFieldErrors>({});
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(true);
  const [generatedPassword, setGeneratedPassword] = useState("");
  const [mailReady, setMailReady] = useState(false);
  const [info, setInfo] = useState("");
  const [balanceNote, setBalanceNote] = useState("");
  const query = params.get("q") || "";

  function setQuery(next: string) {
    const nextParams: Record<string, string> = { month };
    if (deptFilter) nextParams.dept = deptFilter;
    if (next) nextParams.q = next;
    if (showInactive) nextParams.inaktive = "1";
    setParams(nextParams, { replace: true });
  }

  function setShowInactive(next: boolean) {
    const nextParams: Record<string, string> = { month };
    if (deptFilter) nextParams.dept = deptFilter;
    if (query) nextParams.q = query;
    if (next) nextParams.inaktive = "1";
    setParams(nextParams);
  }

  function setMonthParam(next: string) {
    const nextParams: Record<string, string> = { month: next };
    if (deptFilter) nextParams.dept = deptFilter;
    if (query) nextParams.q = query;
    if (showInactive) nextParams.inaktive = "1";
    setParams(nextParams);
  }
  const dirty = open && JSON.stringify(form) !== JSON.stringify(emptyUserForm(form.work_model_id));
  const blocker = useUnsavedGuard(dirty);
  const sendingMail = Boolean(isAdmin && form.send_access_mail && form.web_login && mailReady);
  const passwordRequired = Boolean(isAdmin && form.web_login && !sendingMail);
  const webLoginForced = form.role === "hr" || form.role === "admin" || form.role === "supervisor";
  const visible = users.filter((u) => {
    if (!showInactive && !u.active) return false;
    if (deptFilter === "none" && u.department_id) return false;
    if (deptFilter && deptFilter !== "none" && String(u.department_id) !== deptFilter) return false;
    return matchesQuery(query, [
      u.display_name,
      u.first_name,
      u.last_name,
      u.username,
      u.email,
      u.department_name,
      u.work_model_name,
      u.transponder_id,
    ]);
  });
  const listId = "people-list";
  const [activeIndex, setActiveIndex] = useSearchCursor(
    `${query}|${deptFilter}|${showInactive ? "1" : "0"}|${visible.map((user) => user.id).join(",")}`,
  );

  function openPerson(index: number) {
    const person = visible[index];
    if (person) navigate(personLink(person.id));
  }

  async function load() {
    setLoading(true);
    setBalanceNote("");
    try {
      const [u, m, d, mail] = await Promise.all([
        api.users(),
        api.models(),
        api.departments(),
        api.mailStatus().catch(() => ({ ready: false })),
      ]);
      setUsers(u);
      setModels(m);
      setDepartments(d);
      setMailReady(mail.ready);
      setError("");
      if (m[0] && !form.work_model_id) setForm((f) => ({ ...f, work_model_id: String(m[0].id) }));
    } catch (err) {
      setError(err instanceof Error ? err.message : "Fehler");
      setLoading(false);
      return;
    }
    setLoading(false);
    try {
      const b = await api.balances(month);
      setBalances(Object.fromEntries(b.people.map((row) => [row.user_id, row])));
      setBalanceNote(
        b.people.some((row) => row.total_delta_hours == null)
          ? "Der Gesamtsaldo erscheint nach dem ersten Monatsabschluss. Bis dahin lädt die Liste ohne die ganze Historie."
          : "",
      );
    } catch (err) {
      setError(err instanceof Error ? err.message : "Fehler");
    }
  }

  useEffect(() => {
    rememberMonth(month);
    if (!params.get("month")) {
      const next = Object.fromEntries(params.entries());
      next.month = month;
      setParams(next, { replace: true });
    }
  }, [month, params, setParams]);

  useEffect(() => {
    void load();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [month]);

  function patchForm(patch: Partial<UserForm>) {
    setForm((cur) => ({ ...cur, ...patch }));
    setFieldErrors((cur) => {
      const next = { ...cur };
      for (const key of Object.keys(patch) as (keyof UserFieldErrors)[]) {
        delete next[key];
      }
      return next;
    });
  }

  function resetAndClose() {
    setForm(emptyUserForm(form.work_model_id));
    setGeneratedPassword("");
    setFieldErrors({});
    setError("");
    setCloseConfirm(false);
    setOpen(false);
  }

  function requestClose() {
    if (dirty) setCloseConfirm(true);
    else resetAndClose();
  }

  function onStay() {
    if (blocker.state === "blocked") blocker.reset();
    setCloseConfirm(false);
  }

  function onDiscard() {
    if (blocker.state === "blocked") {
      blocker.proceed();
      return;
    }
    resetAndClose();
  }

  function focusInvalidField() {
    requestAnimationFrame(() => {
      document.querySelector<HTMLElement>("#new-user-form [aria-invalid='true']")?.focus();
    });
  }

  async function onSubmit(e: FormEvent) {
    e.preventDefault();
    setError("");
    setInfo("");
    const nextErrors = validateUserAccount({
      first_name: form.first_name,
      last_name: form.last_name,
      username: form.username,
      email: form.email,
      password: form.password,
      passwordRequired,
      hired_on: form.hired_on,
      left_on: form.left_on,
    });
    setFieldErrors(nextErrors);
    if (firstUserFieldError(nextErrors)) {
      setError("Bitte die markierten Felder ausfüllen.");
      focusInvalidField();
      return;
    }
    if (sendingMail && !form.email.trim()) {
      setNoMailConfirm(true);
      return;
    }
    await createUser(sendingMail);
  }

  function onConfirmNoMail() {
    setNoMailConfirm(false);
    if (!form.password && webLoginForced) {
      patchForm({ send_access_mail: false });
      setFieldErrors((cur) => ({ ...cur, password: "Passwort für die Web-Anmeldung fehlt." }));
      setError("Bitte ein Passwort vergeben.");
      focusInvalidField();
      return;
    }
    void createUser(false);
  }

  async function createUser(withMail: boolean) {
    // Ohne Mail und ohne Passwort gibt es keinen Web-Zugang: dann nur Terminal.
    const webLogin = isAdmin ? form.web_login && (withMail || Boolean(form.password) || webLoginForced) : false;
    try {
      const created = await api.createUser({
        ...form,
        email: form.email.trim() || null,
        work_model_id: form.work_model_id ? Number(form.work_model_id) : null,
        department_id: form.department_id ? Number(form.department_id) : null,
        transponder_id: form.transponder_id.trim() || null,
        role: isAdmin ? form.role : "employee",
        web_login: webLogin,
        password: isAdmin ? form.password || null : null,
        hired_on: form.hired_on || null,
        left_on: form.left_on || null,
        birthday: form.birthday || null,
        vacation_days_year: form.vacation_days_year.trim() === "" ? null : Number(form.vacation_days_year.replace(",", ".")),
        send_access_mail: withMail,
      });
      setGeneratedPassword("");
      setFieldErrors({});
      setForm(emptyUserForm(form.work_model_id));
      setOpen(false);
      if (created.mail_sent) setInfo(`Zugang per Mail an ${created.email} gesendet.`);
      else if (created.mail_error) setError(`Benutzer angelegt, Mail fehlgeschlagen: ${created.mail_error}`);
      await load();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Fehler");
    }
  }

  // Markiert, was Enter öffnet. Ohne Suche wäre die erste Zeile grundlos hervorgehoben.
  const showCursor = query.trim() !== "" || activeIndex > 0;

  function personLink(id: number) {
    const link = new URLSearchParams({ month, from: "personal" });
    if (deptFilter) link.set("dept", deptFilter);
    if (query) link.set("q", query);
    if (showInactive) link.set("inaktive", "1");
    return `/personal/${id}?${link.toString()}`;
  }

  return (
    <div className="pt-2">
      <div className="sticky top-[env(safe-area-inset-top)] z-10 flex flex-wrap items-center justify-between gap-3 border-b border-line bg-bg py-2 print:static">
        <div className="flex w-full items-center justify-between gap-3 md:w-auto">
          <h1 className="text-xl font-medium">Personal</h1>
          {canManage ? (
            <button
              type="button"
              className={
                open
                  ? "rounded-xl border border-line px-3 py-1.5 text-sm"
                  : "rounded-xl bg-primary px-3 py-1.5 text-sm text-white"
              }
              onClick={() => (open ? requestClose() : setOpen(true))}
            >
              {open ? "Schließen" : "Person anlegen"}
            </button>
          ) : null}
        </div>
        <div className="flex flex-wrap items-center gap-2">
          <SearchField
            value={query}
            onChange={setQuery}
            onClear={() => setQuery("")}
            placeholder="Name, Transponder"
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
              onChange={(e) => {
                const next: Record<string, string> = { month };
                if (e.target.value) next.dept = e.target.value;
                if (query) next.q = query;
                if (showInactive) next.inaktive = "1";
                setParams(next);
              }}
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
          <MonthStepper value={month} onChange={setMonthParam} />
          <InactiveToggle checked={showInactive} onChange={setShowInactive} />
        </div>
      </div>
      <LedgerHint />
      {balanceNote ? <p className="mt-2 text-sm text-muted">{balanceNote}</p> : null}
      {info ? <p className="mt-2 text-sm text-present">{info}</p> : null}
      {!open && error ? <p className="mt-2 text-sm text-danger">{error}</p> : null}
      {open && canManage ? (
        <form id="new-user-form" noValidate onSubmit={onSubmit} className="mt-4 space-y-3 rounded-2xl border border-line bg-card p-4">
          <label className="block text-xs text-muted">
            Vorname
            <input
              placeholder="z. B. Anna"
              className={`mt-1 w-full px-3 py-2 ${inputClass(fieldErrors.first_name)}`}
              value={form.first_name}
              onChange={(e) => patchForm({ first_name: e.target.value })}
              aria-invalid={Boolean(fieldErrors.first_name)}
              aria-describedby={fieldErrors.first_name ? "err-first-name" : undefined}
            />
            <FieldError id="err-first-name">{fieldErrors.first_name}</FieldError>
          </label>
          <label className="block text-xs text-muted">
            Nachname
            <input
              placeholder="z. B. PU Berg"
              className={`mt-1 w-full px-3 py-2 ${inputClass(fieldErrors.last_name)}`}
              value={form.last_name}
              onChange={(e) => patchForm({ last_name: e.target.value })}
              aria-invalid={Boolean(fieldErrors.last_name)}
              aria-describedby={fieldErrors.last_name ? "err-last-name" : undefined}
            />
            <FieldError id="err-last-name">{fieldErrors.last_name}</FieldError>
          </label>
          <label className="block text-xs text-muted">
            Benutzername
            <input
              placeholder="zum Anmelden"
              className={`mt-1 w-full px-3 py-2 ${inputClass(fieldErrors.username)}`}
              value={form.username}
              onChange={(e) => patchForm({ username: e.target.value })}
              autoCapitalize="none"
              aria-invalid={Boolean(fieldErrors.username)}
              aria-describedby={fieldErrors.username ? "err-username" : undefined}
            />
            <FieldError id="err-username">{fieldErrors.username}</FieldError>
          </label>
          <label className="block text-xs text-muted">
            E-Mail (optional)
            <input
              type="email"
              placeholder={sendingMail ? "für den Zugangslink" : "optional"}
              className={`mt-1 w-full px-3 py-2 ${inputClass(fieldErrors.email)}`}
              value={form.email}
              onChange={(e) => patchForm({ email: e.target.value })}
              autoCapitalize="none"
              aria-invalid={Boolean(fieldErrors.email)}
              aria-describedby={fieldErrors.email ? "err-email" : undefined}
            />
            <FieldError id="err-email">{fieldErrors.email}</FieldError>
          </label>
          {isAdmin ? (
            <>
              <label className="block text-xs text-muted">
                {passwordRequired ? "Passwort" : "Passwort (optional)"}
                <PasswordField
                  placeholder={passwordRequired ? "mind. 8 Zeichen" : "leer lassen, wenn Mail den Zugang setzt"}
                  autoComplete="new-password"
                  className={`mt-1 w-full px-3 py-2 ${inputClass(fieldErrors.password)}`}
                  value={form.password}
                  onChange={(e) => {
                    patchForm({ password: e.target.value });
                    setGeneratedPassword("");
                  }}
                  aria-invalid={Boolean(fieldErrors.password)}
                  aria-describedby={fieldErrors.password ? "err-password" : undefined}
                />
                <FieldError id="err-password">{fieldErrors.password}</FieldError>
              </label>
              <button
                type="button"
                className="text-sm text-present"
                onClick={() => {
                  const next = generatePassword();
                  patchForm({ password: next });
                  setGeneratedPassword(next);
                }}
              >
                Passwort erzeugen
              </button>
              {generatedPassword ? (
                <p className="rounded-lg bg-bg px-3 py-2 font-mono text-sm">
                  Bitte notieren: {generatedPassword}
                </p>
              ) : null}
            </>
          ) : null}
          <div className="grid grid-cols-2 gap-2">
            <label className="block min-w-0 overflow-hidden text-xs text-muted">
              Eintritt
              <input
                type="date"
                className={`mt-1 h-10 w-full px-2 text-sm ${inputClass(fieldErrors.hired_on)}`}
                value={form.hired_on}
                onChange={(e) => patchForm({ hired_on: e.target.value })}
                aria-invalid={Boolean(fieldErrors.hired_on)}
                aria-describedby={fieldErrors.hired_on ? "err-hired-on" : undefined}
              />
              <FieldError id="err-hired-on">{fieldErrors.hired_on}</FieldError>
            </label>
            <div className="min-w-0 overflow-hidden text-xs text-muted">
              <div className="flex items-baseline justify-between gap-2">
                <label htmlFor="new-left-on">Austritt</label>
                {form.left_on ? (
                  <button type="button" className="text-present" onClick={() => patchForm({ left_on: "" })}>
                    Leeren
                  </button>
                ) : null}
              </div>
              <input
                id="new-left-on"
                key={form.left_on ? "left-set" : "left-empty"}
                type="date"
                className={`mt-1 h-10 w-full px-2 text-sm ${inputClass(fieldErrors.left_on)}`}
                value={form.left_on}
                onChange={(e) => patchForm({ left_on: e.target.value })}
                aria-invalid={Boolean(fieldErrors.left_on)}
                aria-describedby={fieldErrors.left_on ? "err-left-on" : undefined}
              />
              <FieldError id="err-left-on">{fieldErrors.left_on}</FieldError>
            </div>
          </div>
          <label className="block min-w-0 overflow-hidden text-xs text-muted">
            Geburtstag (optional)
            <input
              type="date"
              className="mt-1 h-10 w-full rounded-lg border border-line bg-bg px-2 text-sm"
              value={form.birthday}
              onChange={(e) => patchForm({ birthday: e.target.value })}
            />
          </label>
          <label className="block min-w-0 overflow-hidden text-xs text-muted">
            Urlaubstage/Jahr
            <input
              type="number"
              min={0}
              max={366}
              step={0.5}
              className="mt-1 h-10 w-full rounded-lg border border-line bg-bg px-2 text-sm"
              value={form.vacation_days_year}
              onChange={(e) => patchForm({ vacation_days_year: e.target.value })}
            />
          </label>
          <label className="block text-xs text-muted">
            Transpondernummer (optional)
            <input
              placeholder="wie am Gerät angezeigt"
              className="mt-1 w-full rounded-lg border border-line bg-bg px-3 py-2"
              value={form.transponder_id}
              onChange={(e) => patchForm({ transponder_id: e.target.value })}
            />
          </label>
          {isAdmin ? (
            <>
              <label className="flex items-start gap-3 text-sm">
                <input
                  type="checkbox"
                  className="mt-1"
                  checked={form.web_login}
                  onChange={(e) => patchForm({ web_login: e.target.checked })}
                  disabled={webLoginForced}
                />
                <span>Anmeldung auf der Webseite aktivieren</span>
              </label>
              <label className="flex items-start gap-3 text-sm">
                <input
                  type="checkbox"
                  className="mt-1"
                  checked={form.send_access_mail && form.web_login && mailReady}
                  disabled={!form.web_login || !mailReady}
                  onChange={(e) => patchForm({ send_access_mail: e.target.checked })}
                />
                <span>
                  Zugangsdaten per E-Mail senden
                  {!mailReady ? (
                    <span className="mt-0.5 block text-xs text-muted">
                      Mailserver ist noch nicht eingerichtet (Einstellungen).
                    </span>
                  ) : null}
                </span>
              </label>
              <select
                className="w-full rounded-lg border border-line bg-bg px-3 py-2"
                value={form.role}
                onChange={(e) => {
                  const role = e.target.value;
                  const forceWeb = role === "hr" || role === "admin" || role === "supervisor";
                  patchForm({ role, web_login: forceWeb ? true : form.web_login });
                }}
              >
                <option value="employee">Mitarbeiter</option>
                <option value="supervisor">Vorgesetzt</option>
                <option value="hr">Personal</option>
                <option value="admin">Admin</option>
              </select>
            </>
          ) : (
            <p className="text-xs text-muted">Neue Personen werden als Mitarbeiter ohne Web-Anmeldung angelegt. Rolle, Passwort und Web-Zugang setzt nur ein Administrator.</p>
          )}
          <label className="block text-xs text-muted">
            Abteilung
            <select
              className="mt-1 w-full rounded-lg border border-line bg-bg px-3 py-2 text-sm text-ink"
              value={form.department_id}
              onChange={(e) => patchForm({ department_id: e.target.value })}
            >
              <option value="">Keine Abteilung</option>
              {departments.map((d) => (
                <option key={d.id} value={d.id}>
                  {d.name}
                </option>
              ))}
            </select>
          </label>
          <select
            className="w-full rounded-lg border border-line bg-bg px-3 py-2"
            value={form.work_model_id}
            onChange={(e) => patchForm({ work_model_id: e.target.value })}
          >
            {models.map((m) => (
              <option key={m.id} value={m.id}>
                {m.name}
              </option>
            ))}
          </select>
          {error ? <p className="text-sm text-danger">{error}</p> : null}
          {info ? <p className="text-sm text-present">{info}</p> : null}
          <button type="submit" className="w-full rounded-xl bg-primary py-2 text-white">
            Anlegen
          </button>
        </form>
      ) : null}
      {loading ? <LoadingNote /> : null}
      {!loading && visible.length === 0 ? (
        <p className="mt-8 text-sm text-muted">
          {deptFilter || query.trim() ? "Keine Personen in dieser Auswahl." : "Keine Personen."}
        </p>
      ) : null}
      {!loading ? (
        <div id={listId}>
      <ul className="mt-4 space-y-2 md:hidden">
        {visible.map((u, hit) => {
          const flex = balances[u.id];
          return (
            <li key={u.id} id={searchHitId(listId, hit)} data-search-hit={searchHitId(listId, hit)}>
              <Link to={personLink(u.id)} className={`block rounded-2xl border border-line bg-card px-4 py-3 ${searchHitClass(showCursor && hit === activeIndex)}`}>
                <div className="flex items-start justify-between gap-3">
                  <div>
                    <p className="font-medium">{u.display_name}</p>
                    <p className="text-xs text-muted">
                      {u.username} ·{" "}
                      {{ employee: "Mitarbeiter", supervisor: "Vorgesetzt", hr: "Personal", admin: "Admin" }[u.role] ??
                        u.role}
                      {u.work_model_name ? ` · ${u.work_model_name}` : ""}
                      {u.department_name ? ` · ${u.department_name}` : ""}
                      {u.transponder_id ? " · Terminal" : ""}
                      {u.web_login ? "" : " · nur Terminal"}
                      {u.active ? "" : " · inaktiv"}
                    </p>
                    <div className="mt-1">
                      <SecurityBadges u={u} compact />
                    </div>
                  </div>
                  {flex ? (
                    <div className="shrink-0 text-right text-sm tabular-nums">
                      <p className={hoursTone(flex.delta_hours)}>{signedHours(flex.delta_hours)}</p>
                      <p
                        className={`text-xs ${
                          flex.total_delta_hours == null ? "text-muted" : hoursTone(flex.total_delta_hours)
                        }`}
                      >
                        {flex.total_delta_hours == null ? "— gesamt" : `${signedHours(flex.total_delta_hours)} gesamt`}
                      </p>
                    </div>
                  ) : null}
                </div>
              </Link>
            </li>
          );
        })}
      </ul>
      <div className="mt-4 hidden overflow-x-auto rounded-2xl border border-line md:block">
        <table className="w-full text-left text-sm">
          <thead className="bg-card text-xs uppercase tracking-wider text-muted">
            <tr>
              <th className="px-4 py-3 font-medium">Name</th>
              <th className="px-4 py-3 font-medium">Abteilung</th>
              <th className="px-4 py-3 font-medium">Benutzer</th>
              <th className="px-4 py-3 font-medium">Rolle</th>
              <th className="px-4 py-3 font-medium">Modell</th>
              <th className="px-4 py-3 font-medium">Transponder</th>
              <th className="px-4 py-3 font-medium text-right">Monat</th>
              <th className="px-4 py-3 font-medium text-right">Gesamt</th>
              <th className="px-4 py-3 font-medium">Sicherheit</th>
              <th className="px-4 py-3 font-medium">Status</th>
            </tr>
          </thead>
          <tbody>
            {visible.map((u, hit) => {
              const flex = balances[u.id];
              return (
                <tr
                  key={u.id}
                  data-search-hit={searchHitId(listId, hit)}
                  className={`border-t border-line ${showCursor && hit === activeIndex ? "bg-present/10" : "bg-card"}`}
                >
                  <td className="px-4 py-2.5">
                    <Link to={personLink(u.id)} className="font-medium text-present">
                      {u.display_name}
                    </Link>
                  </td>
                  <td className="px-4 py-2.5 text-muted">{u.department_name ?? "—"}</td>
                  <td className="px-4 py-2.5 text-muted">{u.username}</td>
                  <td className="px-4 py-2.5">
                    {{ employee: "Mitarbeiter", supervisor: "Vorgesetzt", hr: "Personal", admin: "Admin" }[u.role] ??
                      u.role}
                  </td>
                  <td className="px-4 py-2.5 text-muted">{u.work_model_name ?? "—"}</td>
                  <td className="px-4 py-2.5 font-mono text-xs text-muted">{u.transponder_id ?? "—"}</td>
                  <td
                    className={`px-4 py-2.5 text-right tabular-nums ${flex ? hoursTone(flex.delta_hours) : "text-muted"}`}
                  >
                    {flex ? signedHours(flex.delta_hours) : "—"}
                  </td>
                  <td
                    className={`px-4 py-2.5 text-right tabular-nums ${
                      flex && flex.total_delta_hours != null ? hoursTone(flex.total_delta_hours) : "text-muted"
                    }`}
                  >
                    {flex && flex.total_delta_hours != null ? signedHours(flex.total_delta_hours) : "—"}
                  </td>
                  <td className="px-4 py-2.5">
                    <SecurityBadges u={u} />
                  </td>
                  <td className="px-4 py-2.5 text-muted">
                    {u.active ? "aktiv" : "inaktiv"}
                    {u.web_login ? "" : " · nur Terminal"}
                  </td>
                </tr>
              );
            })}
          </tbody>
        </table>
      </div>
        </div>
      ) : null}
      {noMailConfirm ? (
        <ConfirmDialog
          title="Zugangsdaten werden nicht versendet"
          body={
            <>
              <p>
                Es ist keine E-Mail-Adresse hinterlegt. Der Haken „Zugangsdaten per E-Mail senden“ ist gesetzt, wird
                deshalb aber nicht berücksichtigt.
              </p>
              <p className="mt-2">
                {form.password
                  ? "Die Anmeldung auf der Webseite geht mit dem vergebenen Passwort."
                  : webLoginForced
                    ? "Für diese Rolle ist die Anmeldung auf der Webseite nötig. Bitte ein Passwort vergeben."
                    : "Ohne Passwort bleibt die Anmeldung auf der Webseite aus; Stempeln am Terminal geht. Den Web-Zugang kann man später in der Personalakte einrichten."}
              </p>
            </>
          }
          cancelLabel="Abbrechen"
          confirmLabel={!form.password && webLoginForced ? "Passwort vergeben" : "OK"}
          onCancel={() => setNoMailConfirm(false)}
          onConfirm={onConfirmNoMail}
        />
      ) : null}
      {closeConfirm || blocker.state === "blocked" ? (
        <UnsavedChangesDialog onStay={onStay} onDiscard={onDiscard} />
      ) : null}
    </div>
  );
}
