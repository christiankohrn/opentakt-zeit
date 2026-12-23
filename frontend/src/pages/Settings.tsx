import { FormEvent, useEffect, useRef, useState } from "react";
import { Link, useSearchParams } from "react-router-dom";
import { api, ApiError, type DfcomSettings, type EspTerminalSettings, type ImportTokenSettings, type SecurityPolicyValue, type SmtpSettings, type UpdateStatus } from "../api";
import ConfirmDialog from "../components/ConfirmDialog";
import { useAuth } from "../auth";
import { IconAlert, IconCheck, IconChevron, IconDownload, IconInfo } from "../components/Icons";
import HrCalendar from "./HrCalendar";
import HrDepartments from "./HrDepartments";
import HrModels from "./HrModels";
import PasswordField from "../components/PasswordField";
import LoadingNote from "../components/LoadingNote";

const ROLE_LABELS: Record<string, string> = {
  employee: "Mitarbeiter",
  supervisor: "Vorgesetzt",
  hr: "Personal",
  admin: "Admin",
};

const POLICY_LABELS: Record<SecurityPolicyValue, string> = {
  off: "Aus",
  totp: "2FA per App erforderlich",
  passkey: "Passkey erforderlich",
  any: "2FA oder Passkey erforderlich",
};

type TabId =
  | "modelle"
  | "abteilungen"
  | "feiertage"
  | "abrechnung"
  | "sicherheit"
  | "mail"
  | "terminals"
  | "update";

const TABS: { id: TabId; label: string; hint: string; admin?: boolean }[] = [
  { id: "modelle", label: "Arbeitszeitmodelle", hint: "Sollstunden, Pausen, Schichten" },
  { id: "abteilungen", label: "Abteilungen", hint: "Personen gruppieren" },
  { id: "feiertage", label: "Feiertage", hint: "Bundesland, freie Tage" },
  { id: "abrechnung", label: "Abrechnung & Import", hint: "Stichtag, Buchungen übernehmen", admin: true },
  { id: "sicherheit", label: "Anmeldung", hint: "Zweite Stufe je Rolle", admin: true },
  { id: "mail", label: "E-Mail", hint: "Versand von Zugängen und Journalen", admin: true },
  { id: "terminals", label: "Terminals", hint: "Stempelgeräte verbinden", admin: true },
  { id: "update", label: "Update", hint: "Neue Version installieren", admin: true },
];

function TabContent({ id }: { id: TabId }) {
  switch (id) {
    case "modelle":
      return <HrModels />;
    case "abteilungen":
      return <HrDepartments />;
    case "feiertage":
      return <HrCalendar />;
    case "abrechnung":
      return (
        <div className="space-y-3">
          <LedgerCard />
          <ImportCard />
        </div>
      );
    case "sicherheit":
      return <SecurityPolicyCard />;
    case "mail":
      return <MailCard />;
    case "terminals":
      return (
        <>
          <p className="mb-3 text-sm text-muted">
            ESP-Geräte und optionales Datafox-Polling (DFCom). HTTP-Stempeln bleibt parallel nutzbar.
          </p>
          <EspCard />
          <div className="mt-3">
            <DfcomCard />
          </div>
        </>
      );
    case "update":
      return <UpdateCard />;
  }
}

function SecurityPolicyCard() {
  const [policies, setPolicies] = useState<Record<string, SecurityPolicyValue>>({});
  const [roles, setRoles] = useState<string[]>([]);
  const [values, setValues] = useState<SecurityPolicyValue[]>([]);
  const [msg, setMsg] = useState("");
  const [err, setErr] = useState("");
  const [busy, setBusy] = useState(false);
  const [ready, setReady] = useState(false);
  const { refresh } = useAuth();

  useEffect(() => {
    void api
      .securityPolicy()
      .then((p) => {
        setPolicies(p.policies);
        setRoles(p.roles);
        setValues(p.values);
      })
      .catch(() => setErr("Sicherheitsrichtlinie konnte nicht geladen werden."))
      .finally(() => setReady(true));
  }, []);

  async function save() {
    setMsg("");
    setErr("");
    setBusy(true);
    try {
      const next = await api.patchSecurityPolicy(policies);
      setPolicies(next.policies);
      setMsg("Sicherheitsrichtlinie gespeichert.");
      // Gilt die Richtlinie auch für das eigene Konto, führt die App sofort zur Einrichtung.
      void refresh();
    } catch (ex) {
      setErr(ex instanceof ApiError ? ex.message : "Fehler");
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="space-y-3 rounded-2xl border border-line bg-card p-4">
      <p className="text-sm font-medium">Anmelde-Sicherheit erzwingen</p>
      <p className="text-xs text-muted">
        Pro Benutzergruppe festlegen, ob eine zweite Stufe Pflicht ist. Betroffene Personen werden beim nächsten Login
        aufgefordert, 2FA bzw. einen Passkey einzurichten, bevor sie weiterkommen.
      </p>
      {ready ? (
        roles.map((role) => (
        <label key={role} className="flex items-center justify-between gap-3 text-sm">
          <span>{ROLE_LABELS[role] ?? role}</span>
          <select
            className="rounded-lg border border-line bg-bg px-3 py-2 text-sm"
            value={policies[role] ?? "off"}
            onChange={(e) => setPolicies({ ...policies, [role]: e.target.value as SecurityPolicyValue })}
          >
            {values.map((v) => (
              <option key={v} value={v}>
                {POLICY_LABELS[v] ?? v}
              </option>
            ))}
          </select>
        </label>
      ))
      ) : (
        <LoadingNote className="mt-2" />
      )}
      {err ? <p className="text-sm text-danger">{err}</p> : null}
      {msg ? <p className="text-sm text-present">{msg}</p> : null}
      {ready ? (
      <button
        type="button"
        disabled={busy}
        onClick={() => void save()}
        className="w-full rounded-xl bg-primary py-2 text-sm text-white disabled:opacity-60"
      >
        {busy ? "…" : "Richtlinie speichern"}
      </button>
      ) : null}
    </div>
  );
}

const emptySmtp: SmtpSettings = {
  enabled: false,
  host: "",
  port: 587,
  username: "",
  from_addr: "",
  use_tls: true,
  use_ssl: false,
  password_set: false,
  source: "config",
  ready: false,
};

function MailCard() {
  const [form, setForm] = useState<SmtpSettings>(emptySmtp);
  const [password, setPassword] = useState("");
  const [testTo, setTestTo] = useState("");
  const [msg, setMsg] = useState("");
  const [err, setErr] = useState("");
  const [busy, setBusy] = useState(false);
  const [ready, setReady] = useState(false);

  useEffect(() => {
    void api
      .smtpSettings()
      .then(setForm)
      .catch(() => setErr("Mailserver konnte nicht geladen werden."))
      .finally(() => setReady(true));
  }, []);

  async function onSave(e: FormEvent) {
    e.preventDefault();
    setMsg("");
    setErr("");
    setBusy(true);
    try {
      const body: Record<string, unknown> = {
        enabled: form.enabled,
        host: form.host,
        port: Number(form.port) || 587,
        username: form.username,
        from_addr: form.from_addr,
        use_tls: form.use_tls,
        use_ssl: form.use_ssl,
      };
      if (password.trim()) body.password = password.trim();
      const next = await api.patchSmtpSettings(body);
      setForm(next);
      setPassword("");
      setMsg("Mailserver gespeichert.");
    } catch (ex) {
      setErr(ex instanceof ApiError ? ex.message : "Fehler");
    } finally {
      setBusy(false);
    }
  }

  async function onTest() {
    setMsg("");
    setErr("");
    setBusy(true);
    try {
      await api.testSmtp(testTo.trim() || undefined);
      setMsg("Testmail ist unterwegs.");
    } catch (ex) {
      setErr(ex instanceof ApiError ? ex.message : "Fehler");
    } finally {
      setBusy(false);
    }
  }

  if (!ready) {
    return (
      <div className="space-y-3">
        <p className="text-sm text-muted">Zugangsmails, Passwort-Reset und Testversand.</p>
        {err ? <p className="text-sm text-danger">{err}</p> : <LoadingNote className="mt-2" />}
      </div>
    );
  }

  return (
    <div className="space-y-3">
      <p className="text-sm text-muted">Zugangsmails, Passwort-Reset und Testversand.</p>
      {err ? <p className="text-sm text-danger">{err}</p> : null}
      {msg ? <p className="text-sm text-present">{msg}</p> : null}
      <form onSubmit={onSave} className="space-y-3 rounded-2xl border border-line bg-card p-4">
        <p className="text-sm font-medium">Mailserver</p>
        <label className="flex items-start gap-3 text-sm">
          <input
            type="checkbox"
            className="mt-1"
            checked={form.enabled}
            onChange={(e) => setForm({ ...form, enabled: e.target.checked })}
          />
          <span>Mailversand aktiv</span>
        </label>
        <label className="block text-xs text-muted">
          Host
          <input
            className="mt-1 w-full rounded-lg border border-line bg-bg px-3 py-2 text-sm text-ink"
            value={form.host}
            onChange={(e) => setForm({ ...form, host: e.target.value })}
            placeholder="mail.firma.de"
            autoCapitalize="none"
          />
        </label>
        <div className="grid grid-cols-2 gap-2">
          <label className="block text-xs text-muted">
            Port
            <input
              type="number"
              min={1}
              max={65535}
              className="mt-1 w-full rounded-lg border border-line bg-bg px-3 py-2 text-sm text-ink"
              value={form.port}
              onChange={(e) => setForm({ ...form, port: Number(e.target.value) })}
            />
          </label>
          <label className="block text-xs text-muted">
            Benutzer
            <input
              className="mt-1 w-full rounded-lg border border-line bg-bg px-3 py-2 text-sm text-ink"
              value={form.username}
              onChange={(e) => setForm({ ...form, username: e.target.value })}
              autoCapitalize="none"
            />
          </label>
        </div>
        <label className="block text-xs text-muted">
          Passwort {form.password_set ? "(gesetzt, leer lassen zum Behalten)" : ""}
          <PasswordField
            autoComplete="new-password"
            className="mt-1 w-full rounded-lg border border-line bg-bg px-3 py-2 text-sm text-ink"
            value={password}
            onChange={(e) => setPassword(e.target.value)}
            placeholder={form.password_set ? "unverändert" : "SMTP-Passwort"}
          />
        </label>
        <label className="block text-xs text-muted">
          Absender
          <input
            type="email"
            className="mt-1 w-full rounded-lg border border-line bg-bg px-3 py-2 text-sm text-ink"
            value={form.from_addr}
            onChange={(e) => setForm({ ...form, from_addr: e.target.value })}
            placeholder="zeit@firma.de"
          />
        </label>
        <label className="flex items-start gap-3 text-sm">
          <input
            type="checkbox"
            className="mt-1"
            checked={form.use_tls}
            onChange={(e) => setForm({ ...form, use_tls: e.target.checked })}
          />
          <span>STARTTLS (typisch Port 587)</span>
        </label>
        <label className="flex items-start gap-3 text-sm">
          <input
            type="checkbox"
            className="mt-1"
            checked={form.use_ssl}
            onChange={(e) => setForm({ ...form, use_ssl: e.target.checked })}
          />
          <span>SSL (typisch Port 465)</span>
        </label>
        <p className="text-xs text-muted">
          {form.ready ? "Versand ist bereit." : "Zum Versand braucht es Host, Absender und den Haken „aktiv“."}
          {form.source === "config" ? " Aktuell gelten die Werte aus der Server-Config, bis du hier speicherst." : ""}
        </p>
        <button type="submit" disabled={busy} className="w-full rounded-xl bg-primary py-2 text-sm text-white disabled:opacity-60">
          {busy ? "…" : "Mailserver speichern"}
        </button>
      </form>
      <div className="space-y-3 rounded-2xl border border-line bg-card p-4">
        <p className="text-sm font-medium">Testmail</p>
        <label className="block text-xs text-muted">
          Empfänger (leer = deine Adresse)
          <input
            type="email"
            className="mt-1 w-full rounded-lg border border-line bg-bg px-3 py-2 text-sm text-ink"
            value={testTo}
            onChange={(e) => setTestTo(e.target.value)}
            placeholder="du@firma.de"
          />
        </label>
        <button
          type="button"
          disabled={busy}
          onClick={() => void onTest()}
          className="w-full rounded-xl border border-line py-2 text-sm disabled:opacity-60"
        >
          Testmail senden
        </button>
      </div>
    </div>
  );
}

const emptyEsp: EspTerminalSettings = {
  secret: "",
  secret_configured: false,
  secret_source: "",
  ok_line1: "{first_name}",
  ok_line2: "{kind} {flex_month}",
  line_max: 21,
  firmware_version: 0,
  firmware_uploaded: false,
  devices: [],
  placeholders: ["first_name", "display_name", "kind", "flex_month", "flex_total"],
};

function previewLine(template: string, max: number) {
  const sample: Record<string, string> = {
    first_name: "Anna",
    display_name: "Schmidt, Anna",
    kind: "Kommen",
    flex_month: "+2:30",
    flex_total: "+12:30",
  };
  let out = template;
  for (const [key, value] of Object.entries(sample)) out = out.replaceAll(`{${key}}`, value);
  out = out.replace(/\{[a-z_]+\}/g, "").replace(/\s+/g, " ").trim();
  return { text: out.slice(0, max), over: out.length > max, length: out.length };
}

function formatSeen(value: string | null) {
  if (!value) return "noch nicht gesehen";
  const d = new Date(value);
  if (Number.isNaN(d.getTime())) return value;
  return d.toLocaleString("de-DE", { dateStyle: "short", timeStyle: "short" });
}

function EspCard() {
  const [esp, setEsp] = useState<EspTerminalSettings>(emptyEsp);
  const [secretEdited, setSecretEdited] = useState(false);
  const [fwFile, setFwFile] = useState<File | null>(null);
  const [fwVersion, setFwVersion] = useState(2);
  const [devicePass, setDevicePass] = useState<Record<number, string>>({});
  const [msg, setMsg] = useState("");
  const [err, setErr] = useState("");
  const [busy, setBusy] = useState(false);
  const [ready, setReady] = useState(false);

  useEffect(() => {
    void api
      .espTerminalSettings()
      .then((next) => {
        setEsp(next);
        setFwVersion(Math.max(2, (next.firmware_version || 0) + 1));
      })
      .catch(() => setErr("ESP-Terminal konnte nicht geladen werden."))
      .finally(() => setReady(true));
  }, []);

  async function saveEsp() {
    setMsg("");
    setErr("");
    setBusy(true);
    try {
      const next = await api.patchEspTerminalSettings({
        ok_line1: esp.ok_line1,
        ok_line2: esp.ok_line2,
        ...(secretEdited ? { secret: esp.secret } : {}),
      });
      setEsp(next);
      setSecretEdited(false);
      setMsg("ESP-Terminal gespeichert.");
    } catch (ex) {
      setErr(ex instanceof ApiError ? ex.message : "Fehler");
    } finally {
      setBusy(false);
    }
  }

  async function generateEspSecret() {
    setMsg("");
    setErr("");
    setBusy(true);
    try {
      const next = await api.generateEspSecret();
      setEsp(next);
      setSecretEdited(false);
      setMsg("Neues Secret erzeugt. Jetzt kopieren — es wird nicht erneut angezeigt.");
    } catch (ex) {
      setErr(ex instanceof ApiError ? ex.message : "Fehler");
    } finally {
      setBusy(false);
    }
  }

  if (!ready) {
    return (
      <div className="space-y-3">
        {err ? <p className="text-sm text-danger">{err}</p> : <LoadingNote className="mt-2" />}
      </div>
    );
  }

  return (
    <div className="space-y-3">
      {err ? <p className="text-sm text-danger">{err}</p> : null}
      {msg ? <p className="text-sm text-present">{msg}</p> : null}
      <div className="space-y-3 rounded-2xl border border-line bg-card p-4">
        <p className="text-sm font-medium">ESP-Terminal</p>
        <p className="text-sm text-muted">
          Eigenes Gerät (kein Datafox). Kommen/Gehen entscheidet der Server. Geräte melden sich mit ihrer MAC; hier
          benennen, WLAN vorgeben und Firmware per OTA hochladen. OLED: {esp.line_max} Zeichen je Zeile, längere Texte
          werden abgeschnitten. Platzhalter: {esp.placeholders.map((name) => `{${name}}`).join(", ")}.
        </p>
        <label className="block text-xs text-muted">
          Secret (verdeckt gespeichert)
          <PasswordField
            autoComplete="off"
            className="mt-1 w-full rounded-lg border border-line bg-bg px-3 py-2 text-sm text-ink"
            value={esp.secret}
            onChange={(e) => {
              setEsp({ ...esp, secret: e.target.value });
              setSecretEdited(true);
            }}
            placeholder={esp.secret_configured ? "verdeckt — Neues eingeben zum Ändern" : "leer = API aus"}
          />
        </label>
        <div className="flex gap-2">
          <button
            type="button"
            disabled={busy}
            onClick={() => void generateEspSecret()}
            className="flex-1 rounded-xl border border-line py-2 text-sm disabled:opacity-60"
          >
            Neu erzeugen
          </button>
          <button
            type="button"
            disabled={!esp.secret}
            onClick={() => {
              void navigator.clipboard.writeText(esp.secret).then(
                () => setMsg("Secret kopiert."),
                () => setErr("Kopieren nicht möglich."),
              );
            }}
            className="flex-1 rounded-xl border border-line py-2 text-sm disabled:opacity-60"
          >
            Kopieren
          </button>
        </div>
        <p className="text-xs text-muted">
          {esp.secret_configured ? "API ist an." : "Kein Secret — Geräte werden abgewiesen."} Nach einem neuen Secret
          BOOT am Gerät 4 Sekunden halten und das Secret im Portal eintragen.
        </p>
        <label className="block text-xs text-muted">
          Zeile 1
          <input
            className="mt-1 w-full rounded-lg border border-line bg-bg px-3 py-2 text-sm text-ink"
            value={esp.ok_line1}
            onChange={(e) => setEsp({ ...esp, ok_line1: e.target.value })}
          />
        </label>
        {(() => {
          const p = previewLine(esp.ok_line1, esp.line_max);
          return (
            <p className={`text-xs ${p.over ? "text-danger" : "text-muted"}`}>
              Vorschau ({p.length} Zeichen): {p.text || "—"}
              {p.over ? ` — länger als ${esp.line_max}, wird abgeschnitten.` : ""}
            </p>
          );
        })()}
        <label className="block text-xs text-muted">
          Zeile 2
          <input
            className="mt-1 w-full rounded-lg border border-line bg-bg px-3 py-2 text-sm text-ink"
            value={esp.ok_line2}
            onChange={(e) => setEsp({ ...esp, ok_line2: e.target.value })}
          />
        </label>
        {(() => {
          const p = previewLine(esp.ok_line2, esp.line_max);
          return (
            <p className={`text-xs ${p.over ? "text-danger" : "text-muted"}`}>
              Vorschau ({p.length} Zeichen): {p.text || "—"}
              {p.over ? ` — länger als ${esp.line_max}, wird abgeschnitten.` : ""}
            </p>
          );
        })()}
        <button
          type="button"
          disabled={busy}
          onClick={() => void saveEsp()}
          className="w-full rounded-xl bg-primary py-2 text-sm text-white disabled:opacity-60"
        >
          Secret und Display speichern
        </button>

        <div className="space-y-2 border-t border-line pt-3">
          <p className="text-sm font-medium">Geräte</p>
          {esp.devices.length === 0 ? (
            <p className="text-xs text-muted">Noch keines. Sobald ein Terminal bucht oder sich meldet, erscheint es hier.</p>
          ) : null}
          {esp.devices.map((dev) => (
            <div key={dev.id} className="space-y-2 rounded-xl border border-line px-3 py-2">
              <p className="text-xs text-muted">
                ID {dev.device_id}
                {dev.firmware ? ` · FW ${dev.firmware}` : ""}
                {dev.last_ip ? ` · ${dev.last_ip}` : ""}
                {dev.last_ssid ? ` · WLAN ${dev.last_ssid}` : ""}
                {" · "}
                {formatSeen(dev.last_seen_at)}
              </p>
              <label className="block text-xs text-muted">
                Name
                <input
                  className="mt-1 w-full rounded-lg border border-line bg-bg px-3 py-2 text-sm text-ink"
                  value={dev.name}
                  placeholder="z. B. Eingang"
                  onChange={(e) =>
                    setEsp({
                      ...esp,
                      devices: esp.devices.map((d) => (d.id === dev.id ? { ...d, name: e.target.value } : d)),
                    })
                  }
                />
              </label>
              <label className="block text-xs text-muted">
                WLAN vorgeben (SSID, leer = Gerät behält sein WLAN)
                <input
                  className="mt-1 w-full rounded-lg border border-line bg-bg px-3 py-2 text-sm text-ink"
                  value={dev.wifi_ssid}
                  onChange={(e) =>
                    setEsp({
                      ...esp,
                      devices: esp.devices.map((d) => (d.id === dev.id ? { ...d, wifi_ssid: e.target.value } : d)),
                    })
                  }
                />
              </label>
              <label className="block text-xs text-muted">
                WLAN-Passwort {dev.wifi_pass_set ? "(gesetzt, leer lassen zum Behalten)" : ""}
                <PasswordField
                  autoComplete="off"
                  className="mt-1 w-full rounded-lg border border-line bg-bg px-3 py-2 text-sm text-ink"
                  value={devicePass[dev.id] ?? ""}
                  onChange={(e) => setDevicePass({ ...devicePass, [dev.id]: e.target.value })}
                  placeholder={dev.wifi_pass_set ? "unverändert" : "optional"}
                />
              </label>
              <div className="flex gap-2">
                <button
                  type="button"
                  disabled={busy}
                  onClick={() => {
                    void (async () => {
                      setBusy(true);
                      setErr("");
                      try {
                        const body: { name: string; wifi_ssid: string; wifi_pass?: string; clear_wifi?: boolean } = {
                          name: dev.name,
                          wifi_ssid: dev.wifi_ssid,
                        };
                        const pass = (devicePass[dev.id] ?? "").trim();
                        if (pass) body.wifi_pass = pass;
                        if (!dev.wifi_ssid.trim()) body.clear_wifi = true;
                        const next = await api.patchEspDevice(dev.id, body);
                        setEsp({
                          ...esp,
                          devices: esp.devices.map((d) => (d.id === dev.id ? next : d)),
                        });
                        setDevicePass({ ...devicePass, [dev.id]: "" });
                        setMsg("Gerät gespeichert.");
                      } catch (ex) {
                        setErr(ex instanceof ApiError ? ex.message : "Fehler");
                      } finally {
                        setBusy(false);
                      }
                    })();
                  }}
                  className="flex-1 rounded-xl border border-line py-2 text-sm disabled:opacity-60"
                >
                  Gerät speichern
                </button>
              </div>
            </div>
          ))}
        </div>

        <div className="space-y-2 border-t border-line pt-3">
          <p className="text-sm font-medium">Firmware (OTA)</p>
          <p className="text-xs text-muted">
            Mit PlatformIO oder Arduino IDE bauen, dann die <code className="text-xs">firmware.bin</code> hochladen.
            Geräte mit älterer Versionsnummer holen sie selbst (alle 30&nbsp;s). Aktuell auf dem Server:{" "}
            {esp.firmware_uploaded ? `Version ${esp.firmware_version}` : "keine Datei"}. Die im Gerät eingebaute Version
            ist 10.
          </p>
          <div className="grid grid-cols-3 gap-2">
            <label className="col-span-2 block text-xs text-muted">
              firmware.bin
              <input
                type="file"
                accept=".bin,application/octet-stream"
                className="mt-1 w-full text-sm"
                onChange={(e) => setFwFile(e.target.files?.[0] ?? null)}
              />
            </label>
            <label className="block text-xs text-muted">
              Version
              <input
                type="number"
                min={1}
                className="mt-1 w-full rounded-lg border border-line bg-bg px-3 py-2 text-sm text-ink"
                value={fwVersion}
                onChange={(e) => setFwVersion(Number(e.target.value) || 1)}
              />
            </label>
          </div>
          <button
            type="button"
            disabled={busy || !fwFile}
            onClick={() => {
              void (async () => {
                if (!fwFile) return;
                setBusy(true);
                setErr("");
                try {
                  const next = await api.uploadEspFirmware(fwFile, fwVersion);
                  setEsp(next);
                  setFwFile(null);
                  setMsg(`Firmware Version ${next.firmware_version} liegt bereit.`);
                } catch (ex) {
                  setErr(ex instanceof ApiError ? ex.message : "Fehler");
                } finally {
                  setBusy(false);
                }
              })();
            }}
            className="w-full rounded-xl border border-line py-2 text-sm disabled:opacity-60"
          >
            Firmware hochladen
          </button>
        </div>
      </div>
    </div>
  );
}

const emptyDfcom: DfcomSettings = {
  library_ok: false,
  library_path: null,
  poll_enabled: false,
  poll_dry_run: true,
  poll_interval_sec: 20,
  sync_lists: true,
  last_poll: null,
  terminals: [],
};

function DfcomCard() {
  const [dfcom, setDfcom] = useState<DfcomSettings>(emptyDfcom);
  const [termName, setTermName] = useState("Halle");
  const [termHost, setTermHost] = useState("");
  const [termPort, setTermPort] = useState(8000);
  const [msg, setMsg] = useState("");
  const [err, setErr] = useState("");
  const [busy, setBusy] = useState(false);
  const [ready, setReady] = useState(false);

  async function load() {
    try {
      setDfcom(await api.dfcomSettings());
    } finally {
      setReady(true);
    }
  }

  useEffect(() => {
    void load().catch(() => setErr("Terminal-Einstellungen konnten nicht geladen werden."));
  }, []);

  async function saveDfcom() {
    setMsg("");
    setErr("");
    setBusy(true);
    try {
      const next = await api.patchDfcomSettings({
        poll_enabled: dfcom.poll_enabled,
        poll_dry_run: dfcom.poll_dry_run,
        poll_interval_sec: Number(dfcom.poll_interval_sec) || 20,
        sync_lists: dfcom.sync_lists,
      });
      setDfcom(next);
      setMsg("Terminal-Polling gespeichert.");
    } catch (ex) {
      setErr(ex instanceof ApiError ? ex.message : "Fehler");
    } finally {
      setBusy(false);
    }
  }

  async function addTerminal(e: FormEvent) {
    e.preventDefault();
    setMsg("");
    setErr("");
    setBusy(true);
    try {
      await api.createDfcomTerminal({
        name: termName.trim() || "Terminal",
        host: termHost.trim(),
        port: Number(termPort) || 8000,
      });
      setTermHost("");
      await load();
      setMsg("Terminal eingetragen.");
    } catch (ex) {
      setErr(ex instanceof ApiError ? ex.message : "Fehler");
    } finally {
      setBusy(false);
    }
  }

  async function pollNow() {
    setMsg("");
    setErr("");
    setBusy(true);
    try {
      const report = await api.pollDfcom();
      await load();
      if (report.error) setErr(report.error);
      else setMsg("Polling ausgeführt.");
    } catch (ex) {
      setErr(ex instanceof ApiError ? ex.message : "Fehler");
    } finally {
      setBusy(false);
    }
  }

  async function pushListsNow() {
    setMsg("");
    setErr("");
    setBusy(true);
    try {
      const report = await api.pushDfcomLists();
      await load();
      if (report.error) setErr(report.error);
      else setMsg("Personalliste geschrieben.");
    } catch (ex) {
      setErr(ex instanceof ApiError ? ex.message : "Fehler");
    } finally {
      setBusy(false);
    }
  }

  if (!ready) {
    return (
      <div className="space-y-3">
        <p className="text-sm text-muted">Datafox MasterIV per Polling. HTTP-Stempeln bleibt parallel nutzbar.</p>
        {err ? <p className="text-sm text-danger">{err}</p> : <LoadingNote className="mt-2" />}
      </div>
    );
  }

  return (
    <div className="space-y-3">
      <p className="text-sm text-muted">Datafox MasterIV per Polling. HTTP-Stempeln bleibt parallel nutzbar.</p>
      {err ? <p className="text-sm text-danger">{err}</p> : null}
      {msg ? <p className="text-sm text-present">{msg}</p> : null}
      <div className="space-y-3 rounded-2xl border border-line bg-card p-4">
        <p className="text-sm font-medium">Datafox-Polling (DFCom)</p>
        <p className="text-sm text-muted">
          Der Server holt Buchungen per TCP vom Terminal (typisch Port 8000), Tabelle{" "}
          <code className="text-xs">Stempelung</code> (Kommen = Kennzeichen 0, Gehen = 1). Dafür muss die Maschine die
          Geräte erreichen, und <code className="text-xs">libDFCom.so</code> muss lokal gebaut sein.
        </p>
        <p className="text-sm text-muted">
          Im Normalbetrieb bestätigt der Server die Buchung (Datensatz wird gelöscht), setzt die Uhrzeit und schreibt
          die Liste PERSONAL (Name, Zeitkonto, genommene Urlaubstage). Im Testbetrieb wird nur gelesen.
        </p>
        <p className="text-xs text-muted">
          {dfcom.library_ok
            ? `Bibliothek gefunden${dfcom.library_path ? `: ${dfcom.library_path}` : "."}`
            : "libDFCom.so fehlt noch. Auf dem Server: bash /opt/zeiterfassung/deploy/install-dfcom.sh"}
        </p>
        <label className="flex items-start gap-3 text-sm">
          <input
            type="checkbox"
            className="mt-1"
            checked={dfcom.poll_enabled}
            onChange={(e) => setDfcom({ ...dfcom, poll_enabled: e.target.checked })}
          />
          <span>Polling aktiv (im Hintergrund, alle {dfcom.poll_interval_sec} s)</span>
        </label>
        <label className="flex items-start gap-3 text-sm">
          <input
            type="checkbox"
            className="mt-1"
            checked={dfcom.poll_dry_run}
            onChange={(e) => setDfcom({ ...dfcom, poll_dry_run: e.target.checked })}
          />
          <span>Testbetrieb: Buchungen nicht bestätigen (nicht vom Terminal löschen, nicht in Opentakt speichern)</span>
        </label>
        <label className="flex items-start gap-3 text-sm">
          <input
            type="checkbox"
            className="mt-1"
            checked={dfcom.sync_lists}
            onChange={(e) => setDfcom({ ...dfcom, sync_lists: e.target.checked })}
          />
          <span>Personalliste und Konten aufs Terminal schreiben (nur Normalbetrieb, nur wenn sich etwas geändert hat)</span>
        </label>
        <label className="block text-xs text-muted">
          Intervall (Sekunden)
          <input
            type="number"
            min={10}
            max={300}
            className="mt-1 w-full rounded-lg border border-line bg-bg px-3 py-2 text-sm text-ink"
            value={dfcom.poll_interval_sec}
            onChange={(e) => setDfcom({ ...dfcom, poll_interval_sec: Number(e.target.value) })}
          />
        </label>
        {dfcom.poll_dry_run ? (
          <p className="text-xs text-muted">
            Im Testbetrieb bleibt der älteste Datensatz auf dem Gerät. Es wird immer nur dieser eine gelesen, bis der
            Haken aus ist.
          </p>
        ) : null}
        <button
          type="button"
          disabled={busy}
          onClick={() => void saveDfcom()}
          className="w-full rounded-xl bg-primary py-2 text-sm text-white disabled:opacity-60"
        >
          Polling speichern
        </button>
        <form onSubmit={(e) => void addTerminal(e)} className="space-y-2 border-t border-line pt-3">
          <p className="text-sm font-medium">Terminals</p>
          {dfcom.terminals.length === 0 ? <p className="text-xs text-muted">Noch kein Gerät.</p> : null}
          <ul className="space-y-2">
            {dfcom.terminals.map((term) => (
              <li key={term.id} className="rounded-xl border border-line px-3 py-2 text-sm">
                <div className="flex items-start justify-between gap-2">
                  <div>
                    <p className="font-medium">
                      {term.name}{" "}
                      <span className="font-normal text-muted">
                        {term.host}:{term.port}
                      </span>
                    </p>
                    <p className="mt-1 text-xs text-muted">{term.last_summary || "Noch nicht gepollt."}</p>
                  </div>
                  <button
                    type="button"
                    className="text-xs text-danger"
                    disabled={busy}
                    onClick={() => {
                      void (async () => {
                        setBusy(true);
                        setErr("");
                        try {
                          await api.deleteDfcomTerminal(term.id);
                          await load();
                        } catch (ex) {
                          setErr(ex instanceof ApiError ? ex.message : "Fehler");
                        } finally {
                          setBusy(false);
                        }
                      })();
                    }}
                  >
                    Entfernen
                  </button>
                </div>
              </li>
            ))}
          </ul>
          <div className="grid grid-cols-6 gap-2">
            <label className="col-span-2 block text-xs text-muted">
              Name
              <input
                className="mt-1 w-full rounded-lg border border-line bg-bg px-3 py-2 text-sm text-ink"
                value={termName}
                onChange={(e) => setTermName(e.target.value)}
              />
            </label>
            <label className="col-span-3 block text-xs text-muted">
              Host / IP
              <input
                className="mt-1 w-full rounded-lg border border-line bg-bg px-3 py-2 text-sm text-ink"
                value={termHost}
                onChange={(e) => setTermHost(e.target.value)}
                placeholder="192.168.1.50"
                autoCapitalize="none"
              />
            </label>
            <label className="col-span-1 block text-xs text-muted">
              Port
              <input
                type="number"
                min={1}
                max={65535}
                className="mt-1 w-full rounded-lg border border-line bg-bg px-3 py-2 text-sm text-ink"
                value={termPort}
                onChange={(e) => setTermPort(Number(e.target.value))}
              />
            </label>
          </div>
          <button type="submit" disabled={busy} className="w-full rounded-xl border border-line py-2 text-sm disabled:opacity-60">
            Terminal hinzufügen
          </button>
        </form>
        <button
          type="button"
          disabled={busy}
          onClick={() => void pollNow()}
          className="w-full rounded-xl border border-line py-2 text-sm disabled:opacity-60"
        >
          Jetzt pollen
        </button>
        <button
          type="button"
          disabled={busy || dfcom.poll_dry_run}
          onClick={() => void pushListsNow()}
          className="w-full rounded-xl border border-line py-2 text-sm disabled:opacity-60"
        >
          Personalliste jetzt schreiben
        </button>
      </div>
    </div>
  );
}

function formatLedgerDay(value: string) {
  return new Date(value + "T12:00:00").toLocaleDateString("de-DE");
}

function ImportCard() {
  const [state, setState] = useState<ImportTokenSettings>({ token: "", configured: false, source: "" });
  const [edited, setEdited] = useState(false);
  const [msg, setMsg] = useState("");
  const [err, setErr] = useState("");
  const [busy, setBusy] = useState(false);
  const [ready, setReady] = useState(false);

  useEffect(() => {
    api
      .importTokenSettings()
      .then(setState)
      .catch(() => setErr("Import-Token konnte nicht geladen werden."))
      .finally(() => setReady(true));
  }, []);

  async function save() {
    setMsg("");
    setErr("");
    setBusy(true);
    try {
      const next = await api.patchImportToken(edited ? { token: state.token } : {});
      setState(next);
      setEdited(false);
      setMsg("Import-Token gespeichert.");
    } catch (ex) {
      setErr(ex instanceof ApiError ? ex.message : "Fehler");
    } finally {
      setBusy(false);
    }
  }

  async function rotate() {
    setMsg("");
    setErr("");
    setBusy(true);
    try {
      const next = await api.rotateImportToken();
      setState(next);
      setEdited(false);
      setMsg("Neues Token erzeugt. Jetzt kopieren — es wird nicht erneut angezeigt.");
    } catch (ex) {
      setErr(ex instanceof ApiError ? ex.message : "Fehler");
    } finally {
      setBusy(false);
    }
  }

  if (!ready) {
    return (
      <div className="space-y-3">
        {err ? <p className="text-sm text-danger">{err}</p> : <LoadingNote className="mt-2" />}
      </div>
    );
  }

  return (
    <div className="space-y-3 rounded-2xl border border-line bg-card p-4">
      <p className="text-sm font-medium">Buchungs-Import</p>
      <p className="text-sm text-muted">
        Token für die laufende Buchungs-Übernahme (Header Authorization: Bearer). Verdeckt gespeichert, Rotation wird
        protokolliert.
      </p>
      {err ? <p className="text-sm text-danger">{err}</p> : null}
      {msg ? <p className="text-sm text-present">{msg}</p> : null}
      <label className="block text-xs text-muted">
        Token (verdeckt gespeichert)
        <PasswordField
          autoComplete="off"
          className="mt-1 w-full rounded-lg border border-line bg-bg px-3 py-2 text-sm text-ink"
          value={state.token}
          onChange={(e) => {
            setState({ ...state, token: e.target.value });
            setEdited(true);
          }}
          placeholder={state.configured ? "verdeckt — Neues eingeben zum Ändern" : "leer = Import aus"}
        />
      </label>
      <div className="flex gap-2">
        <button
          type="button"
          disabled={busy}
          onClick={() => void save()}
          className="flex-1 rounded-xl bg-primary py-2 text-sm text-white disabled:opacity-60"
        >
          Speichern
        </button>
        <button
          type="button"
          disabled={busy}
          onClick={() => void rotate()}
          className="flex-1 rounded-xl border border-line py-2 text-sm disabled:opacity-60"
        >
          Neu erzeugen
        </button>
        <button
          type="button"
          disabled={!state.token}
          onClick={() => {
            void navigator.clipboard.writeText(state.token).then(
              () => setMsg("Token kopiert."),
              () => setErr("Kopieren nicht möglich."),
            );
          }}
          className="flex-1 rounded-xl border border-line py-2 text-sm disabled:opacity-60"
        >
          Kopieren
        </button>
      </div>
      <p className="text-xs text-muted">{state.configured ? "Import ist an." : "Kein Token — Import abgewiesen."}</p>
    </div>
  );
}

function formatDateTime(value: string | null | undefined) {
  if (!value) return "—";
  const d = new Date(value);
  if (Number.isNaN(d.getTime())) return value;
  return d.toLocaleString("de-DE", { dateStyle: "medium", timeStyle: "short" });
}

type UpdatePhase = "idle" | "updating" | "reconnect" | "reload";
type UpdateTone = "ok" | "info" | "busy" | "danger" | "muted";

const UPDATE_POLL_MS = 3000;
const UPDATE_POLL_MAX = 240;

const UPDATE_TONES: Record<UpdateTone, string> = {
  ok: "bg-ok/15 text-ok",
  info: "bg-present/15 text-present",
  busy: "bg-present/15 text-present",
  danger: "bg-danger/15 text-danger",
  muted: "bg-muted/15 text-muted",
};

/** Ein Zustand, eine Überschrift. Alles Weitere steht unter Details. */
function updateView(s: UpdateStatus, phase: UpdatePhase): { tone: UpdateTone; title: string; text: string } {
  if (phase === "reload") return { tone: "ok", title: "Update fertig", text: "Die Seite lädt neu …" };
  if (phase === "reconnect") {
    return { tone: "busy", title: "Dienst startet neu", text: "Die Seite lädt danach von selbst neu." };
  }
  if (phase === "updating" || s.update.state === "running") {
    return { tone: "busy", title: "Update läuft", text: "Das dauert ein paar Minuten. Die Seite lädt danach von selbst neu." };
  }
  if (s.update.state === "failed") {
    return { tone: "danger", title: "Update fehlgeschlagen", text: s.update.error || "Der Grund steht im Protokoll." };
  }
  if (!s.remote) {
    return s.update.state === "done"
      ? { tone: "ok", title: "Update installiert", text: `Fertig: ${formatDateTime(s.update.finished_at)}` }
      : { tone: "muted", title: "Noch nicht geprüft", text: "Prüfen zeigt, ob es ein Update gibt." };
  }
  switch (s.comparison) {
    case "current":
      return { tone: "ok", title: "Auf dem neuesten Stand", text: `Zuletzt geprüft: ${formatDateTime(s.last_check)}` };
    case "behind":
      return {
        tone: "info",
        title: "Update verfügbar",
        text: s.behind_by === 1 ? "1 neue Änderung" : s.behind_by ? `${s.behind_by} neue Änderungen` : "Es gibt einen neueren Stand.",
      };
    case "ahead":
      return { tone: "muted", title: "Neuer als GitHub", text: "Der installierte Stand liegt noch nicht auf GitHub." };
    case "diverged":
      return { tone: "muted", title: "Abweichender Stand", text: "Der installierte Stand liegt so nicht auf GitHub." };
    default:
      return { tone: "muted", title: "Installierter Stand unbekannt", text: "Ein Update bringt den Server auf den neuesten Stand." };
  }
}

function UpdateIcon({ tone }: { tone: UpdateTone }) {
  return (
    <span className={`flex h-10 w-10 shrink-0 items-center justify-center rounded-full ${UPDATE_TONES[tone]}`}>
      {tone === "busy" ? (
        <span
          className="h-5 w-5 animate-spin rounded-full border-2 border-current border-t-transparent motion-reduce:animate-none"
          aria-hidden
        />
      ) : tone === "ok" ? (
        <IconCheck className="h-5 w-5" />
      ) : tone === "info" ? (
        <IconDownload className="h-5 w-5" />
      ) : tone === "danger" ? (
        <IconAlert className="h-5 w-5" />
      ) : (
        <IconInfo className="h-5 w-5" />
      )}
    </span>
  );
}

function UpdateCard() {
  const [status, setStatus] = useState<UpdateStatus | null>(null);
  const [err, setErr] = useState("");
  const [checking, setChecking] = useState(false);
  const [confirm, setConfirm] = useState(false);
  const [phase, setPhase] = useState<UpdatePhase>("idle");
  const timer = useRef<number | undefined>(undefined);
  const alive = useRef(true);

  useEffect(() => {
    alive.current = true;
    void api
      .updateStatus()
      .then((next) => {
        if (!alive.current) return;
        setStatus(next);
        if (next.update.state === "running") waitForUpdate();
      })
      .catch(() => setErr("Update-Status konnte nicht geladen werden."));
    return () => {
      alive.current = false;
      window.clearTimeout(timer.current);
    };
  }, []);

  /** Fragt bis zum Ende des Updates nach. Fehler sind dabei normal: Der Dienst startet zwischendurch neu. */
  function waitForUpdate() {
    let tries = 0;
    setPhase("updating");
    async function tick() {
      tries += 1;
      try {
        const next = await api.updateStatus();
        if (!alive.current) return;
        setStatus(next);
        if (next.update.state === "done") {
          setPhase("reload");
          timer.current = window.setTimeout(() => window.location.reload(), 1500);
          return;
        }
        if (next.update.state !== "running") {
          setPhase("idle");
          return;
        }
      } catch {
        if (!alive.current) return;
        setPhase("reconnect");
      }
      if (tries >= UPDATE_POLL_MAX) {
        setPhase("idle");
        setErr("Das Update dauert ungewöhnlich lange. Bitte den Server prüfen.");
        return;
      }
      timer.current = window.setTimeout(() => void tick(), UPDATE_POLL_MS);
    }
    timer.current = window.setTimeout(() => void tick(), UPDATE_POLL_MS);
  }

  async function onCheck() {
    setErr("");
    setChecking(true);
    try {
      setStatus(await api.checkUpdate());
    } catch (ex) {
      setErr(ex instanceof ApiError ? ex.message : "Prüfen hat nicht geklappt.");
    } finally {
      setChecking(false);
    }
  }

  async function onApply() {
    setConfirm(false);
    setErr("");
    try {
      setStatus(await api.applyUpdate());
      waitForUpdate();
    } catch (ex) {
      setErr(ex instanceof ApiError ? ex.message : "Update konnte nicht gestartet werden.");
    }
  }

  if (!status) {
    return err ? <p className="text-sm text-danger">{err}</p> : <LoadingNote className="mt-2" />;
  }

  const view = updateView(status, phase);
  const running = phase !== "idle" || status.update.state === "running";
  const failed = !running && status.update.state === "failed";
  const canInstall = status.supported && status.remote !== null && (status.comparison !== "current" || failed);
  // Bei eigenen Ständen wäre „Update“ falsch: GitHub ist dort nicht neuer.
  const replaces = status.comparison === "ahead" || status.comparison === "diverged";
  const log = status.update.log_tail ?? [];
  const primary = "flex-1 rounded-xl bg-primary py-2 text-sm text-white disabled:opacity-60";
  const secondary = "flex-1 rounded-xl border border-line py-2 text-sm disabled:opacity-60";

  return (
    <div className="space-y-4 rounded-2xl border border-line bg-card p-4">
      <div className="flex items-start gap-3" role="status">
        <UpdateIcon tone={view.tone} />
        <div className="min-w-0">
          <p className="font-medium">{view.title}</p>
          <p className="text-sm text-muted">{view.text}</p>
          {!running && !failed && status.comparison === "behind" && status.remote?.message ? (
            <p className="mt-1 line-clamp-2 text-sm">{status.remote.message}</p>
          ) : null}
        </div>
      </div>
      {err ? (
        <p className="text-sm text-danger" role="alert">
          {err}
        </p>
      ) : null}
      {failed && log.length > 0 ? (
        <details className="text-sm">
          <summary className="cursor-pointer text-muted">Protokoll</summary>
          <pre className="mt-2 max-h-48 overflow-auto rounded-lg bg-bg p-2 text-xs">{log.join("\n")}</pre>
        </details>
      ) : null}
      {!running ? (
        <div className="flex flex-col gap-2 sm:flex-row-reverse">
          {canInstall ? (
            <button
              type="button"
              disabled={checking}
              onClick={() => setConfirm(true)}
              className={replaces ? secondary : primary}
            >
              {failed ? "Erneut versuchen" : replaces ? "Stand von GitHub installieren" : "Update installieren"}
            </button>
          ) : null}
          <button
            type="button"
            disabled={checking}
            onClick={() => void onCheck()}
            className={status.remote || status.update.state === "done" ? secondary : primary}
          >
            {checking ? "Prüfe …" : "Jetzt prüfen"}
          </button>
        </div>
      ) : null}
      {!status.supported && status.unsupported_reason ? (
        <p className="text-xs text-muted">{status.unsupported_reason}</p>
      ) : null}
      <details className="border-t border-line pt-3 text-sm">
        <summary className="cursor-pointer text-muted">Details</summary>
        <dl className="mt-2 grid grid-cols-[auto_1fr] gap-x-4 gap-y-1">
          <dt className="text-muted">Installiert</dt>
          <dd>
            {status.installed.version}
            {status.installed.commit_short ? ` (${status.installed.commit_short})` : ""}
            {status.installed.commit_date ? ` · ${formatDateTime(status.installed.commit_date)}` : ""}
          </dd>
          {status.remote ? (
            <>
              <dt className="text-muted">Auf GitHub</dt>
              <dd>
                <a className="underline" href={status.remote.url} target="_blank" rel="noreferrer">
                  {status.remote.commit_short}
                </a>
                {status.remote.date ? ` · ${formatDateTime(status.remote.date)}` : ""}
              </dd>
            </>
          ) : null}
          {status.last_check ? (
            <>
              <dt className="text-muted">Letzte Prüfung</dt>
              <dd>{formatDateTime(status.last_check)}</dd>
            </>
          ) : null}
          {status.update.finished_at ? (
            <>
              <dt className="text-muted">Letztes Update</dt>
              <dd>
                {formatDateTime(status.update.finished_at)}
                {status.update.state === "failed" ? " · fehlgeschlagen" : ""}
              </dd>
            </>
          ) : null}
          <dt className="text-muted">Quelle</dt>
          <dd className="break-words">
            {status.source.repo} ({status.source.branch})
          </dd>
        </dl>
      </details>
      {confirm ? (
        <ConfirmDialog
          title={replaces ? "Stand von GitHub installieren?" : "Update installieren?"}
          confirmLabel="Installieren"
          cancelLabel="Abbrechen"
          onCancel={() => setConfirm(false)}
          onConfirm={() => void onApply()}
          body={
            replaces
              ? "Der installierte Stand wird durch den von GitHub ersetzt. Die Datenbank wird vorher gesichert, die Oberfläche ist kurz nicht erreichbar."
              : "Die Datenbank wird vorher gesichert. Die Oberfläche ist kurz nicht erreichbar."
          }
        />
      ) : null}
    </div>
  );
}

function LedgerCard() {
  const [day, setDay] = useState("");
  const [land, setLand] = useState("NW");
  const [msg, setMsg] = useState("");
  const [busy, setBusy] = useState(false);
  const [warn, setWarn] = useState(false);

  useEffect(() => {
    void api.orgSettings().then((settings) => {
      setDay(settings.ledger_from ?? "");
      setLand(settings.bundesland);
    });
  }, []);

  async function save() {
    setBusy(true);
    setMsg("");
    try {
      const next = await api.patchOrgSettings({
        bundesland: land,
        ledger_from: day || null,
        confirm_closed: true,
      });
      setDay(next.ledger_from ?? "");
      setWarn(false);
      setMsg(
        next.ledger_from
          ? `Abrechnung ab ${formatLedgerDay(next.ledger_from)}.`
          : "Kein Stichtag eingetragen.",
      );
    } catch (err) {
      setWarn(false);
      setMsg(err instanceof ApiError ? err.message : "Speichern fehlgeschlagen");
    } finally {
      setBusy(false);
    }
  }

  const when = day ? formatLedgerDay(day) : "";

  return (
    <form
      className="space-y-2 rounded-2xl border border-line bg-card p-4"
      onSubmit={(e: FormEvent) => {
        e.preventDefault();
        setMsg("");
        setWarn(true);
      }}
    >
      <p className="text-sm font-medium">Abrechnung ab</p>
      <p className="text-xs text-muted">
        Ab diesem Tag wird der Saldo gerechnet und können Monate abgeschlossen werden. Der Eintritt darf früher liegen
        und bleibt für Jubiläen gespeichert.
      </p>
      <p className="text-xs text-muted">
        Ohne Stichtag zählt das Zeitkonto ab dem Eintritt, und Mitarbeitende sehen ihren Gesamtsaldo nur, wenn für sie
        ein eigener Startsaldo mit Datum eingetragen ist.
      </p>
      <label className="block text-sm">
        Stichtag
        <input
          type="date"
          value={day}
          onChange={(e) => setDay(e.target.value)}
          className="mt-1 block rounded-lg border border-line bg-bg px-2 py-1"
        />
      </label>
      <button type="submit" disabled={busy} className="rounded-xl bg-primary px-3 py-2 text-sm text-white">
        {busy ? "Speichern …" : "Stichtag speichern"}
      </button>
      {msg ? <p className="text-sm text-muted">{msg}</p> : null}
      {warn ? (
        <ConfirmDialog
          title={day ? "Stichtag wirklich speichern?" : "Stichtag wirklich entfernen?"}
          danger
          busy={busy}
          confirmLabel={busy ? "Speichern …" : day ? "Trotzdem speichern" : "Trotzdem entfernen"}
          cancelLabel="Abbrechen"
          onCancel={() => {
            if (!busy) setWarn(false);
          }}
          onConfirm={() => void save()}
          body={
            day ? (
              <div className="space-y-2 text-ink">
                <p className="font-medium text-danger">Das gilt für alle Personen und lässt sich nicht rückgängig machen.</p>
                <ul className="list-disc space-y-1 pl-4">
                  <li>Abschlüsse vor dem {when} werden gelöscht.</li>
                  <li>Der Saldo zählt erst ab diesem Tag. Stempel davor bleiben in den Tagen stehen und zählen nicht mehr mit.</li>
                  <li>Der Eintritt bleibt für Jubiläen gespeichert.</li>
                  <li>Monate ab dem Stichtag werden neu gerechnet.</li>
                </ul>
              </div>
            ) : (
              <div className="space-y-2 text-ink">
                <p className="font-medium text-danger">Ohne Stichtag rechnet die Abrechnung wieder ab dem Eintritt.</p>
                <p>Vorhandene Abschlüsse werden neu gerechnet. Bei langen Beschäftigungen dauert das sehr lange.</p>
                <p>Mitarbeitende ohne eigenen Startsaldo sehen dann keinen Gesamtsaldo mehr.</p>
              </div>
            )
          }
        />
      ) : null}
    </form>
  );
}

export default function Settings() {
  const { user } = useAuth();
  const [params] = useSearchParams();
  const tabs = TABS.filter((item) => !item.admin || user?.role === "admin");
  const chosen = tabs.find((item) => item.id === params.get("tab"));
  // Am Desktop steht immer ein Bereich offen, auf dem Handy zuerst die Liste.
  const current = chosen ?? tabs[0];
  // Besuchte Bereiche bleiben im Hintergrund, damit halbe Eingaben den Wechsel überstehen.
  const [visited, setVisited] = useState<TabId[]>([]);

  useEffect(() => {
    setVisited((cur) => (cur.includes(current.id) ? cur : [...cur, current.id]));
  }, [current.id]);

  return (
    <div className="pt-2">
      {chosen ? (
        <Link to="/einstellungen" className="text-sm text-muted lg:hidden">
          ← Einstellungen
        </Link>
      ) : null}
      <h1 className={`text-xl font-medium ${chosen ? "hidden lg:block" : ""}`}>Einstellungen</h1>
      <div className="mt-4 lg:grid lg:grid-cols-[15rem_minmax(0,1fr)] lg:items-start lg:gap-8">
        <nav aria-label="Einstellungen" className={chosen ? "hidden lg:block" : ""}>
          <ul className="divide-y divide-line overflow-hidden rounded-2xl border border-line bg-card lg:divide-y-0 lg:p-1.5">
            {tabs.map((item) => (
              <li key={item.id}>
                <Link
                  to={`/einstellungen?tab=${item.id}`}
                  aria-current={item.id === current.id ? "page" : undefined}
                  className={`flex items-center justify-between gap-3 px-4 py-3 lg:rounded-xl lg:px-3 lg:py-2 ${
                    item.id === current.id ? "lg:bg-primary lg:text-white" : ""
                  }`}
                >
                  <span>
                    <span className="block lg:text-sm lg:font-medium">{item.label}</span>
                    <span className="block text-sm text-muted lg:hidden">{item.hint}</span>
                  </span>
                  <IconChevron className="h-5 w-5 shrink-0 text-muted lg:hidden" />
                </Link>
              </li>
            ))}
          </ul>
        </nav>
        <div className={chosen ? "" : "hidden lg:block"}>
          {tabs
            .filter((item) => item.id === current.id || visited.includes(item.id))
            .map((item) => (
              <div
                key={item.id}
                hidden={item.id !== current.id}
                className={item.admin ? "max-w-2xl" : ""}
              >
                {item.admin ? <h2 className="mb-3 text-lg font-medium">{item.label}</h2> : null}
                <TabContent id={item.id} />
              </div>
            ))}
        </div>
      </div>
    </div>
  );
}
