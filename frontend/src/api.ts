import type {
  AuthenticationResponseJSON,
  PublicKeyCredentialCreationOptionsJSON,
  PublicKeyCredentialRequestOptionsJSON,
  RegistrationResponseJSON,
} from "@simplewebauthn/browser";

export type Role = "employee" | "supervisor" | "hr" | "admin";
export type PunchKind = "in" | "out" | "break_start" | "break_end";
export type WorkState = "away" | "in" | "break";

export type User = {
  id: number;
  username: string;
  first_name?: string;
  last_name?: string;
  display_name: string;
  email: string | null;
  role: Role;
  active: boolean;
  work_model_id: number | null;
  work_model_name?: string | null;
  department_id?: number | null;
  department_name?: string | null;
  auth_source: string;
  auto_break: boolean;
  transponder_id: string | null;
  web_login: boolean;
  hired_on: string | null;
  left_on: string | null;
  birthday: string | null;
  vacation_days_year: number | null;
  opening_balance_hours?: number;
  opening_balance_on?: string | null;
  flex_cap_hours?: number | null;
  skip_flex_on_close?: boolean;
  journal_by_mail?: boolean;
  totp_enabled?: boolean;
  passkey_count?: number;
  security_setup_required?: string | null;
};

export type LedgerEntry = {
  id: number;
  kind: "time" | "vacation";
  day: string;
  amount: number;
  reason: string;
};

export type UserLedger = {
  year: number;
  opening_balance_hours: number | null;
  opening_balance_on: string | null;
  time_entries: LedgerEntry[];
  vacation_allowance: number | null;
  vacation_days: { day: string; note: string }[];
  vacation_entries: LedgerEntry[];
  vacation_remaining: number | null;
};

export type SecurityPolicyValue = "off" | "totp" | "passkey" | "any";

export type SecurityPolicy = {
  policies: Record<string, SecurityPolicyValue>;
  roles: string[];
  values: SecurityPolicyValue[];
};

export type DaySummary = {
  date: string;
  first_in: string | null;
  last_out: string | null;
  work_hours: number;
  break_hours: number;
  soll_hours: number;
  delta_hours: number;
  open: boolean;
  warnings: string[];
  shift?: string | null;
  auto_break_minutes: number;
  accepted: { reason: string; at: string } | null;
  absence: { kind: string; note: string | null } | null;
  calendar: { kind: string; name: string; source: string } | null;
  weekday: number;
  model_id?: number | null;
  model_name?: string | null;
  day_model?: boolean;
  punches: { id: number; kind: string; time: string; source: string; device_id?: string | null; terminal_name?: string; voided: boolean }[];
  span_punches?: { id: number; kind: string; time: string; source: string; device_id?: string | null; terminal_name?: string; voided: boolean }[];
};

export type Status = {
  state: WorkState;
  allowed: PunchKind[];
  since: string | null;
  display_name: string;
  org_name: string;
  server_time: string;
  flex_hours: number;
  /** Fehlt, solange weder Stichtag noch eigener Startsaldo gesetzt ist. */
  total_flex_hours: number | null;
  recent_days: DaySummary[];
};

export type OrgSettings = {
  bundesland: string;
  bundesland_name: string;
  states: Record<string, string>;
  ledger_from?: string | null;
  ledger_missing_for: number;
};

export type WorkModelAssignment = {
  id: number;
  work_model_id: number;
  work_model_name: string;
  valid_from: string;
  created_at: string;
};

export type CorridorDay = {
  start?: string | null;
  end?: string | null;
  pause_start?: string | null;
  pause_end?: string | null;
};

export type ShiftCorridor = {
  name: string;
  days?: Record<string, CorridorDay>;
  start?: string | null;
  end?: string | null;
};

export type BreakRule = {
  after_hours: number;
  minutes: number;
};

export type WorkModel = {
  id: number;
  name: string;
  kind: string;
  hours_mon: number;
  hours_tue: number;
  hours_wed: number;
  hours_thu: number;
  hours_fri: number;
  hours_sat: number;
  hours_sun: number;
  round_start_before: number;
  round_start_after: number;
  round_end_before: number;
  round_end_after: number;
  round_first_threshold: number;
  round_first_step: number;
  round_last_threshold: number;
  round_last_step: number;
  booking_corridor: Record<string, CorridorDay>;
  shifts: ShiftCorridor[];
  break_rules: BreakRule[];
  break_mode?: "threshold" | "fixed" | "full";
  fixed_breaks?: Record<string, CorridorDay>;
  closed_months: number;
  notice?: string | null;
};

export type Department = {
  id: number;
  name: string;
  user_count: number;
};

export type FlexBalance = {
  user_id: number;
  work_hours: number;
  soll_hours: number;
  delta_hours: number;
  total_delta_hours: number | null;
};

export type ClosingJob = {
  running: boolean;
  kind: string;
  year: number;
  month: number;
  done: number;
  total: number;
  rows: number;
  error: string | null;
};

export type AbsenceDaysRow = {
  user_id: number;
  display_name: string;
  period_days: number;
  year_days: number;
  sick_days?: number;
};

export type PlannerDay = {
  day: string;
  kind: string;
};

export type PlannerPerson = {
  user_id: number;
  display_name: string;
  department_id: number | null;
  department_name: string | null;
  active: boolean;
  vacation_allowance: number | null;
  vacation_taken: number;
  vacation_planned: number;
  vacation_remaining: number | null;
  days: PlannerDay[];
};

export type PlannerCalendarDay = {
  day: string;
  kind: string;
  name: string;
};

export type VacationPlanner = {
  from: string;
  to: string;
  year: number;
  as_of: string;
  calendar: PlannerCalendarDay[];
  people: PlannerPerson[];
};

export type MonthBalanceRow = {
  user_id: number;
  display_name: string;
  flex_prev: number;
  flex_month: number;
  flex_total: number;
  vacation_prev: number;
  vacation_month: number;
  vacation_total: number;
  vacation_future: number;
  sick_prev: number;
  sick_month: number;
  sick_total: number;
};

export type JubileeEvent = {
  user_id: number;
  display_name: string;
  date: string;
  origin_date: string;
  kind: string;
  label: string;
  years: number;
};

export type JournalLine = {
  type: "day" | "week" | "month";
  label: string;
  start: string;
  end: string;
  segment_hours: number | null;
  pause_hours: number | null;
  work_hours: number | null;
  soll_hours: number | null;
  delta_hours: number | null;
  shift: string;
  hours_20_24: number | null;
  hours_0_4: number | null;
  hours_4_6: number | null;
  remark: string;
};

export type JournalWages = {
  hours_20_24: number;
  hours_0_4: number;
  hours_4_6: number;
  hours_1_plus_3: number;
};

export type JournalAccounts = {
  flex_prev: number;
  flex_month: number;
  flex_total: number;
  vacation_month: number;
  vacation_planned: number;
  vacation_allowance: number | null;
  vacation_remaining_prev: number | null;
  vacation_remaining: number | null;
};

export type JournalReport = {
  user_id: number;
  display_name: string;
  month: string;
  month_label: string;
  rows: JournalLine[];
  wages: JournalWages;
  accounts: JournalAccounts;
};

export type NightHoursRow = {
  user_id: number;
  display_name: string;
  hours_20_24: number;
  hours_0_4: number;
  hours_4_6: number;
  hours_1_plus_3: number;
};

export type SmtpSettings = {
  enabled: boolean;
  host: string;
  port: number;
  username: string;
  from_addr: string;
  use_tls: boolean;
  use_ssl: boolean;
  password_set: boolean;
  source: string;
  ready: boolean;
};

export type TerminalDevice = {
  id: number;
  name: string;
  host: string;
  port: number;
  device_address: number;
  enabled: boolean;
  last_poll_at: string | null;
  last_ok_at: string | null;
  last_error: string;
  last_summary: string;
};

export type EspDevice = {
  id: number;
  device_id: string;
  name: string;
  firmware: number;
  last_ssid: string;
  last_ip: string;
  last_seen_at: string | null;
  wifi_ssid: string;
  wifi_pass_set: boolean;
};

export type EspTerminalSettings = {
  secret: string;
  secret_configured: boolean;
  secret_source: string;
  ok_line1: string;
  ok_line2: string;
  line_max: number;
  firmware_version: number;
  firmware_uploaded: boolean;
  devices: EspDevice[];
  placeholders: string[];
};

export type ImportTokenSettings = {
  token: string;
  configured: boolean;
  source: string;
};

export type DfcomSettings = {
  library_ok: boolean;
  library_path: string | null;
  poll_enabled: boolean;
  poll_dry_run: boolean;
  poll_interval_sec: number;
  sync_lists: boolean;
  last_poll: {
    at?: string;
    dry_run?: boolean;
    error?: string;
    devices?: { host: string; read: number; stored: number; preview: number; quit: number; lists_written?: number; error: string }[];
  } | null;
  terminals: TerminalDevice[];
};

export type UserCreateResult = User & {
  mail_sent?: boolean | null;
  mail_error?: string | null;
};

export type VacationRequest = {
  id: number;
  start: string;
  end: string;
  days: number;
  note: string;
  status: "open" | "approved" | "rejected" | "withdrawn";
  decision_note: string;
  created_at: string;
};

export type VacationRequestRow = VacationRequest & {
  user_id: number;
  display_name: string;
  department_name: string | null;
  remaining_year: number;
  remaining_after: number | null;
  away: string[];
  own: boolean;
};

export type MyVacation = {
  year: number;
  allowance: number | null;
  taken: number;
  planned: number;
  remaining: number | null;
  requests: VacationRequest[];
  upcoming: { start: string; end: string; days: number }[];
};

export type PlausibilityDay = {
  date: string;
  warnings: string[];
  first_in: string | null;
  follow_up: string | null;
};

export type UpdateInstalled = {
  version: string;
  commit: string | null;
  commit_short: string | null;
  commit_date: string | null;
  message: string;
};

export type UpdateRemote = {
  commit: string;
  commit_short: string;
  date: string | null;
  message: string;
  url: string;
};

export type UpdateRun = {
  state: "idle" | "running" | "done" | "failed";
  requested_by?: string | null;
  started_at?: string | null;
  finished_at?: string | null;
  from_commit?: string | null;
  to_commit?: string | null;
  error?: string | null;
  log_tail?: string[];
};

export type UpdateStatus = {
  supported: boolean;
  unsupported_reason: string | null;
  installed: UpdateInstalled;
  source: { repo: string; branch: string; url: string };
  remote: UpdateRemote | null;
  comparison: "unknown" | "current" | "behind" | "ahead" | "diverged";
  behind_by: number | null;
  last_check: string | null;
  update: UpdateRun;
};

export class ApiError extends Error {
  status: number;
  detail: unknown;
  constructor(status: number, message: string, detail?: unknown) {
    super(message);
    this.status = status;
    this.detail = detail;
  }
}

export function closedMonthDetail(err: unknown): string | null {
  if (!(err instanceof ApiError) || err.status !== 409 || !err.detail || typeof err.detail !== "object") return null;
  const body = err.detail as { code?: string; message?: string };
  if (body.code !== "closed_month") return null;
  return body.message || "Dieser Monat ist abgeschlossen.";
}

export const AUTH_EVENT = "ze:unauthorized";

function reportQuery(params: Record<string, string | number | null | undefined>) {
  const q = new URLSearchParams();
  for (const [key, value] of Object.entries(params)) {
    if (value === undefined || value === null) continue;
    q.set(key, String(value));
  }
  return q.toString();
}

function userIdsQuery(userIds: number[] | null | undefined) {
  if (userIds === null || userIds === undefined) return undefined;
  return userIds.join(",");
}

async function downloadFile(path: string, filename: string) {
  const res = await fetch(path, { credentials: "include", cache: "no-store" });
  if (!res.ok) {
    const text = await res.text();
    let data: unknown = null;
    try {
      data = text ? JSON.parse(text) : null;
    } catch {
      data = { detail: text };
    }
    if (res.status === 401) {
      window.dispatchEvent(new CustomEvent(AUTH_EVENT, { detail: { path } }));
    }
    const detail =
      typeof data === "object" && data && "detail" in data
        ? String((data as { detail: unknown }).detail)
        : res.statusText;
    throw new ApiError(res.status, detail);
  }
  const blob = await res.blob();
  const url = URL.createObjectURL(blob);
  const a = document.createElement("a");
  a.href = url;
  a.download = filename;
  document.body.appendChild(a);
  a.click();
  a.remove();
  URL.revokeObjectURL(url);
}

function apiMessage(status: number, raw: unknown): string {
  const text =
    raw && typeof raw === "object" && "message" in raw ? String((raw as { message: unknown }).message) : String(raw ?? "");
  if (status === 502 || status === 504 || /<\s*html|gateway time-out|bad gateway/i.test(text)) {
    return "Die Anfrage hat zu lange gedauert und wurde vom Webserver abgebrochen. Die Berechnung läuft oft noch weiter. Bitte kurz warten und neu laden.";
  }
  return text || "Fehler";
}

async function request<T>(path: string, init: RequestInit = {}): Promise<T> {
  const headers = new Headers(init.headers);
  const isForm = typeof FormData !== "undefined" && init.body instanceof FormData;
  if (init.body && !isForm && !headers.has("Content-Type")) {
    headers.set("Content-Type", "application/json");
  }
  const res = await fetch(path, { ...init, headers, credentials: "include", cache: "no-store" });
  if (res.status === 204) return undefined as T;
  const text = await res.text();
  let data: unknown = null;
  try {
    data = text ? JSON.parse(text) : null;
  } catch {
    data = { detail: text };
  }
  if (!res.ok) {
    if (res.status === 401 && !path.startsWith("/api/auth/")) {
      window.dispatchEvent(new CustomEvent(AUTH_EVENT, { detail: { path } }));
    }
    const raw = typeof data === "object" && data && "detail" in data ? (data as { detail: unknown }).detail : res.statusText;
    throw new ApiError(res.status, apiMessage(res.status, raw), raw);
  }
  return data as T;
}

export type Meta = {
  org_name: string;
  version: string;
};

export type MfaChallenge = { mfa_required: true; methods: string[] };
export type LoginResult = User | MfaChallenge;

export function isMfaChallenge(result: LoginResult): result is MfaChallenge {
  return typeof result === "object" && result !== null && (result as MfaChallenge).mfa_required === true;
}

export type Passkey = {
  id: number;
  name: string;
  created_at: string;
  last_used_at: string | null;
};

export type SecurityStatus = {
  totp_enabled: boolean;
  backup_codes_remaining: number;
  can_use_password: boolean;
  passkeys: Passkey[];
};

export type TotpSetup = {
  secret: string;
  otpauth_uri: string;
  qr_svg: string;
};

export const api = {
  meta: () => request<Meta>("/api/meta"),
  login: (username: string, password: string) =>
    request<LoginResult>("/api/auth/login", {
      method: "POST",
      body: JSON.stringify({ username, password }),
    }),
  verifyMfa: (code: string) =>
    request<User>("/api/auth/mfa", {
      method: "POST",
      body: JSON.stringify({ code }),
    }),
  passkeyLoginOptions: (username?: string) =>
    request<PublicKeyCredentialRequestOptionsJSON>("/api/auth/passkey/options", {
      method: "POST",
      body: JSON.stringify({ username: username || null }),
    }),
  passkeyLoginVerify: (credential: AuthenticationResponseJSON) =>
    request<User>("/api/auth/passkey/verify", {
      method: "POST",
      body: JSON.stringify({ credential }),
    }),
  logout: () => request<{ ok: boolean }>("/api/auth/logout", { method: "POST" }),
  me: () => request<User>("/api/auth/me"),
  securityStatus: () => request<SecurityStatus>("/api/me/security"),
  totpSetup: () => request<TotpSetup>("/api/me/totp/setup", { method: "POST" }),
  totpEnable: (code: string) =>
    request<{ backup_codes: string[] }>("/api/me/totp/enable", {
      method: "POST",
      body: JSON.stringify({ code }),
    }),
  totpDisable: (password: string, code: string) =>
    request<{ ok: boolean }>("/api/me/totp/disable", {
      method: "POST",
      body: JSON.stringify({ password, code }),
    }),
  totpRegenerateBackupCodes: (code: string) =>
    request<{ backup_codes: string[] }>("/api/me/totp/backup-codes", {
      method: "POST",
      body: JSON.stringify({ code }),
    }),
  passkeyRegisterOptions: () =>
    request<PublicKeyCredentialCreationOptionsJSON>("/api/me/passkeys/register/options", { method: "POST" }),
  passkeyRegisterVerify: (credential: RegistrationResponseJSON, name: string) =>
    request<Passkey>("/api/me/passkeys/register/verify", {
      method: "POST",
      body: JSON.stringify({ credential, name }),
    }),
  passkeys: () => request<Passkey[]>("/api/me/passkeys"),
  renamePasskey: (id: number, name: string) =>
    request<Passkey>(`/api/me/passkeys/${id}`, { method: "PATCH", body: JSON.stringify({ name }) }),
  deletePasskey: (id: number) => request(`/api/me/passkeys/${id}`, { method: "DELETE" }),
  forgotPassword: (username_or_email: string) =>
    request<{ ok: boolean }>("/api/auth/forgot", {
      method: "POST",
      body: JSON.stringify({ username_or_email }),
    }),
  passwordTokenInfo: (token: string) =>
    request<{ username: string; display_name: string; purpose: string }>(
      `/api/auth/password-token?token=${encodeURIComponent(token)}`,
    ),
  setPasswordWithToken: (token: string, password: string) =>
    request<{ ok: boolean }>("/api/auth/password-token", {
      method: "POST",
      body: JSON.stringify({ token, password }),
    }),
  changePassword: (current_password: string, new_password: string) =>
    request<{ ok: boolean }>("/api/me/password", {
      method: "POST",
      body: JSON.stringify({ current_password, new_password }),
    }),
  status: () => request<Status>("/api/me/status"),
  punch: (kind: PunchKind, clientEventId: string, deviceTime: string) =>
    request("/api/me/punches", {
      method: "POST",
      body: JSON.stringify({
        kind,
        client_event_id: clientEventId,
        device_time: deviceTime,
      }),
    }),
  myDays: (month: string) =>
    request<{ month: string; days: DaySummary[]; month_flex: number; total_flex: number | null }>(
      `/api/me/days?month=${month}`,
    ),
  users: () => request<User[]>("/api/hr/users"),
  createUser: (body: Record<string, unknown>) =>
    request<UserCreateResult>("/api/hr/users", { method: "POST", body: JSON.stringify(body) }),
  patchUser: (id: number, body: Record<string, unknown>) =>
    request<User>(`/api/hr/users/${id}`, { method: "PATCH", body: JSON.stringify(body) }),
  patchUserSettings: (
    id: number,
    body: { auto_break?: boolean; transponder_id?: string | null; web_login?: boolean },
  ) => request<User>(`/api/hr/users/${id}/settings`, { method: "PATCH", body: JSON.stringify(body) }),
  patchUserAccount: (
    id: number,
    body: {
      username?: string;
      first_name?: string;
      last_name?: string;
      display_name?: string;
      email?: string | null;
      role?: string;
      active?: boolean;
      password?: string;
      hired_on?: string | null;
      left_on?: string | null;
      birthday?: string | null;
      vacation_days_year?: number | null;
      department_id?: number | null;
      opening_balance_hours?: number;
      opening_balance_on?: string | null;
      flex_cap_hours?: number | null;
      skip_flex_on_close?: boolean;
      journal_by_mail?: boolean;
      confirm_closed?: boolean;
    },
  ) => request<User>(`/api/hr/users/${id}/account`, { method: "PATCH", body: JSON.stringify(body) }),
  myVacation: () => request<MyVacation>("/api/me/vacation"),
  vacationPreview: (start: string, end: string) =>
    request<{ days: number; year: number; remaining_after: number | null }>(
      `/api/me/vacation-preview?start=${start}&end=${end}`,
    ),
  requestVacation: (body: { start: string; end: string; note: string }) =>
    request<VacationRequest>("/api/me/vacation-requests", { method: "POST", body: JSON.stringify(body) }),
  withdrawVacation: (id: number) => request(`/api/me/vacation-requests/${id}`, { method: "DELETE" }),
  vacationRequests: () => request<VacationRequestRow[]>("/api/hr/vacation-requests"),
  vacationRequestCount: () => request<{ open: number }>("/api/hr/vacation-requests/count"),
  approveVacation: (id: number, confirmClosed = false) =>
    request<{ days: number }>(`/api/hr/vacation-requests/${id}/approve`, {
      method: "POST",
      body: JSON.stringify({ confirm_closed: confirmClosed }),
    }),
  rejectVacation: (id: number, reason: string) =>
    request(`/api/hr/vacation-requests/${id}/reject`, { method: "POST", body: JSON.stringify({ reason }) }),
  userLedger: (id: number, year: number) =>
    request<UserLedger>(`/api/hr/users/${id}/ledger?year=${year}`),
  createLedgerEntry: (
    id: number,
    body: { kind: "time" | "vacation"; day: string; amount: number; reason: string; confirm_closed?: boolean },
  ) => request<LedgerEntry>(`/api/hr/users/${id}/ledger`, { method: "POST", body: JSON.stringify(body) }),
  deleteLedgerEntry: (id: number, entryId: number, confirmClosed = false) =>
    request(`/api/hr/users/${id}/ledger/${entryId}?confirm_closed=${confirmClosed ? "true" : "false"}`, { method: "DELETE" }),
  models: () => request<WorkModel[]>("/api/hr/work-models"),
  createModel: (body: Record<string, unknown>) =>
    request<WorkModel>("/api/hr/work-models", { method: "POST", body: JSON.stringify(body) }),
  updateModel: (id: number, body: Record<string, unknown>) =>
    request<WorkModel>(`/api/hr/work-models/${id}`, { method: "PATCH", body: JSON.stringify(body) }),
  departments: () => request<Department[]>("/api/hr/departments"),
  createDepartment: (body: { name: string }) =>
    request<Department>("/api/hr/departments", { method: "POST", body: JSON.stringify(body) }),
  patchDepartment: (id: number, body: { name: string }) =>
    request<Department>(`/api/hr/departments/${id}`, { method: "PATCH", body: JSON.stringify(body) }),
  deleteDepartment: (id: number) => request(`/api/hr/departments/${id}`, { method: "DELETE" }),
  deleteUser: (id: number) => request(`/api/hr/users/${id}`, { method: "DELETE" }),
  userModels: (userId: number) => request<WorkModelAssignment[]>(`/api/hr/users/${userId}/work-models`),
  assignUserModel: (userId: number, body: { work_model_id: number; valid_from: string; confirm_closed?: boolean }) =>
    request<WorkModelAssignment>(`/api/hr/users/${userId}/work-models`, { method: "POST", body: JSON.stringify(body) }),
  deleteUserModel: (userId: number, assignmentId: number, confirmClosed = false) =>
    request(`/api/hr/users/${userId}/work-models/${assignmentId}?confirm_closed=${confirmClosed ? "true" : "false"}`, {
      method: "DELETE",
    }),
  userDays: (id: number, month: string) =>
    request<{ user: User; month: string; days: DaySummary[]; month_flex: number; total_flex: number; closed?: boolean }>(
      `/api/hr/users/${id}/days?month=${month}`,
    ),
  replaceDay: (
    userId: number,
    day: string,
    body: { reason: string; punches: { kind: PunchKind; time: string }[]; confirm_closed?: boolean },
  ) => request(`/api/hr/users/${userId}/days/${day}`, { method: "PUT", body: JSON.stringify(body) }),
  acceptDay: (userId: number, day: string, reason: string) =>
    request(`/api/hr/users/${userId}/days/${day}/accept`, { method: "POST", body: JSON.stringify({ reason }) }),
  revokeAccept: (userId: number, day: string) =>
    request(`/api/hr/users/${userId}/days/${day}/accept`, { method: "DELETE" }),
  createAbsences: (
    userId: number,
    body: { kind: string; start: string; end: string; note?: string; confirm_closed?: boolean },
  ) => request(`/api/hr/users/${userId}/absences`, { method: "POST", body: JSON.stringify(body) }),
  deleteAbsence: (userId: number, day: string, confirmClosed = false) =>
    request(`/api/hr/users/${userId}/absences/${day}?confirm_closed=${confirmClosed ? "true" : "false"}`, { method: "DELETE" }),
  setDayModel: (userId: number, day: string, body: { work_model_id: number; confirm_closed?: boolean }) =>
    request<{ ok: boolean; work_model_id: number | null; work_model_name: string | null }>(
      `/api/hr/users/${userId}/days/${day}/model`,
      { method: "PUT", body: JSON.stringify(body) },
    ),
  clearDayModel: (userId: number, day: string, confirmClosed = false) =>
    request(`/api/hr/users/${userId}/days/${day}/model?confirm_closed=${confirmClosed ? "true" : "false"}`, {
      method: "DELETE",
    }),
  orgSettings: () => request<OrgSettings>("/api/hr/settings"),
  patchOrgSettings: (body: { bundesland: string; confirm_closed?: boolean; ledger_from?: string | null }) =>
    request<OrgSettings>("/api/hr/settings", {
      method: "PATCH",
      body: JSON.stringify(body),
    }),
  securityPolicy: () => request<SecurityPolicy>("/api/hr/security-policy"),
  patchSecurityPolicy: (policies: Record<string, string>) =>
    request<SecurityPolicy>("/api/hr/security-policy", { method: "PATCH", body: JSON.stringify({ policies }) }),
  mailStatus: () => request<{ ready: boolean }>("/api/hr/mail-status"),
  smtpSettings: () => request<SmtpSettings>("/api/hr/smtp"),
  patchSmtpSettings: (body: Record<string, unknown>) =>
    request<SmtpSettings>("/api/hr/smtp", { method: "PATCH", body: JSON.stringify(body) }),
  testSmtp: (to?: string) =>
    request<{ ok: boolean }>("/api/hr/smtp/test", { method: "POST", body: JSON.stringify({ to: to || null }) }),
  dfcomSettings: () => request<DfcomSettings>("/api/hr/dfcom"),
  patchDfcomSettings: (body: {
    poll_enabled?: boolean;
    poll_dry_run?: boolean;
    poll_interval_sec?: number;
    sync_lists?: boolean;
  }) => request<DfcomSettings>("/api/hr/dfcom", { method: "PATCH", body: JSON.stringify(body) }),
  pollDfcom: () =>
    request<{ dry_run: boolean; error: string; devices: { host: string; read: number; error: string }[] }>(
      "/api/hr/dfcom/poll",
      { method: "POST" },
    ),
  pushDfcomLists: () =>
    request<{ dry_run: boolean; error: string; devices: { host: string; lists_written?: number; error: string }[] }>(
      "/api/hr/dfcom/lists",
      { method: "POST" },
    ),
  espTerminalSettings: () => request<EspTerminalSettings>("/api/hr/esp-terminal"),
  patchEspTerminalSettings: (body: { ok_line1?: string; ok_line2?: string; secret?: string }) =>
    request<EspTerminalSettings>("/api/hr/esp-terminal", { method: "PATCH", body: JSON.stringify(body) }),
  generateEspSecret: () => request<EspTerminalSettings>("/api/hr/esp-terminal/secret", { method: "POST" }),
  importTokenSettings: () => request<ImportTokenSettings>("/api/hr/import"),
  patchImportToken: (body: { token?: string }) =>
    request<ImportTokenSettings>("/api/hr/import", { method: "PATCH", body: JSON.stringify(body) }),
  rotateImportToken: () => request<ImportTokenSettings>("/api/hr/import/token", { method: "POST" }),
  patchEspDevice: (
    id: number,
    body: { name?: string; wifi_ssid?: string; wifi_pass?: string; clear_wifi?: boolean },
  ) => request<EspDevice>(`/api/hr/esp-terminal/devices/${id}`, { method: "PATCH", body: JSON.stringify(body) }),
  uploadEspFirmware: async (file: File, version: number) => {
    const body = new FormData();
    body.append("file", file);
    body.append("version", String(version));
    return request<EspTerminalSettings>("/api/hr/esp-terminal/firmware", { method: "POST", body });
  },
  createDfcomTerminal: (body: { name: string; host: string; port: number; device_address?: number; enabled?: boolean }) =>
    request<TerminalDevice>("/api/hr/dfcom/terminals", { method: "POST", body: JSON.stringify(body) }),
  patchDfcomTerminal: (id: number, body: Partial<{ name: string; host: string; port: number; device_address: number; enabled: boolean }>) =>
    request<TerminalDevice>(`/api/hr/dfcom/terminals/${id}`, { method: "PATCH", body: JSON.stringify(body) }),
  deleteDfcomTerminal: (id: number) => request<{ ok: boolean }>(`/api/hr/dfcom/terminals/${id}`, { method: "DELETE" }),
  sendAccessMail: (id: number) => request<{ ok: boolean }>(`/api/hr/users/${id}/access-mail`, { method: "POST" }),
  calendar: (year: number) =>
    request<{ id: number | null; day: string; kind: string; name: string; source: string }[]>(
      `/api/hr/calendar?year=${year}`,
    ),
  upsertCalendar: (body: { day: string; kind: string; name: string; confirm_closed?: boolean }) =>
    request(`/api/hr/calendar`, { method: "POST", body: JSON.stringify(body) }),
  deleteCalendar: (id: number, confirmClosed = false) =>
    request(`/api/hr/calendar/${id}?confirm_closed=${confirmClosed ? "true" : "false"}`, { method: "DELETE" }),
  closings: () =>
    request<{ months: { year: number; month: number; people: number; closed_at: string | null }[] }>("/api/hr/closings"),
  closingDetail: (year: number, month: number) =>
    request<{
      year: number;
      month: number;
      people: {
        user_id: number;
        display_name: string;
        flex_hours: number;
        opening_balance_hours: number;
        opening_balance_on: string | null;
      }[];
    }>(`/api/hr/closings/${year}/${month}`),
  closingJob: () => request<ClosingJob>("/api/hr/closings/job"),
  closeMonth: (year: number, month: number) =>
    request<ClosingJob>("/api/hr/closings", { method: "POST", body: JSON.stringify({ year, month }) }),
  recalculateClosing: (year: number, month: number) =>
    request<ClosingJob>(`/api/hr/closings/${year}/${month}/recalculate`, { method: "POST" }),
  plausibility: (month: string) =>
    request<{
      month: string;
      people: {
        user: User;
        model_name: string | null;
        issue_count: number;
        days_with_issues: number;
        counts: Record<string, number>;
        days: PlausibilityDay[];
      }[];
    }>(`/api/hr/plausibility?month=${month}`),
  correct: (userId: number, body: Record<string, unknown>) =>
    request(`/api/hr/users/${userId}/corrections`, { method: "POST", body: JSON.stringify(body) }),
  balances: (month: string) =>
    request<{ month: string; people: FlexBalance[] }>(`/api/hr/balances?month=${month}`),
  sickDays: (from: string, to: string, userIds?: number[] | null) =>
    request<{ from: string; to: string; year: number; people: AbsenceDaysRow[] }>(
      `/api/hr/reports/sick-days?${reportQuery({ from, to, user_ids: userIdsQuery(userIds) })}`,
    ),
  vacationDays: (from: string, to: string, userIds?: number[] | null) =>
    request<{ from: string; to: string; year: number; people: AbsenceDaysRow[] }>(
      `/api/hr/reports/vacation-days?${reportQuery({ from, to, user_ids: userIdsQuery(userIds) })}`,
    ),
  vacationPlanner: (from: string, to: string, userIds?: number[] | null) =>
    request<VacationPlanner>(
      `/api/hr/reports/vacation-planner?${reportQuery({ from, to, user_ids: userIdsQuery(userIds) })}`,
    ),
  monthBalances: (month: string, asOf: string, userIds?: number[] | null) =>
    request<{ month: string; as_of: string; note: string; people: MonthBalanceRow[] }>(
      `/api/hr/reports/month-balances?${reportQuery({ month, as_of: asOf, user_ids: userIdsQuery(userIds) })}`,
    ),
  jubilees: (year: number, half: number, userIds?: number[] | null) =>
    request<{ year: number; half: number; events: JubileeEvent[] }>(
      `/api/hr/reports/jubilees?${reportQuery({ year, half, user_ids: userIdsQuery(userIds) })}`,
    ),
  nightHours: (month: string, userIds?: number[] | null) =>
    request<{ month: string; people: NightHoursRow[] }>(
      `/api/hr/reports/night-hours?${reportQuery({ month, user_ids: userIdsQuery(userIds) })}`,
    ),
  journals: (month: string, userIds?: number[] | null) =>
    request<{ month: string; people: JournalReport[] }>(
      `/api/hr/reports/journal?${reportQuery({ month, user_ids: userIdsQuery(userIds) })}`,
    ),
  downloadExportCsv: async (month: string, userId?: number) => {
    const q = new URLSearchParams({ month });
    if (userId) q.set("user_id", String(userId));
    await downloadFile(`/api/hr/export.csv?${q}`, `zeiten-${month}.csv`);
  },
  downloadSickDaysCsv: (from: string, to: string, userIds?: number[] | null) =>
    downloadFile(
      `/api/hr/reports/sick-days.csv?${reportQuery({ from, to, user_ids: userIdsQuery(userIds) })}`,
      `krankheitstage-${from}-${to}.csv`,
    ),
  downloadSickDaysPdf: (from: string, to: string, userIds?: number[] | null) =>
    downloadFile(
      `/api/hr/reports/sick-days.pdf?${reportQuery({ from, to, user_ids: userIdsQuery(userIds) })}`,
      `krankheitstage-${from}-${to}.pdf`,
    ),
  downloadVacationDaysCsv: (from: string, to: string, userIds?: number[] | null) =>
    downloadFile(
      `/api/hr/reports/vacation-days.csv?${reportQuery({ from, to, user_ids: userIdsQuery(userIds) })}`,
      `urlaubstage-${from}-${to}.csv`,
    ),
  downloadVacationDaysPdf: (from: string, to: string, userIds?: number[] | null) =>
    downloadFile(
      `/api/hr/reports/vacation-days.pdf?${reportQuery({ from, to, user_ids: userIdsQuery(userIds) })}`,
      `urlaubstage-${from}-${to}.pdf`,
    ),
  downloadVacationPlannerCsv: (from: string, to: string, userIds?: number[] | null) =>
    downloadFile(
      `/api/hr/reports/vacation-planner.csv?${reportQuery({ from, to, user_ids: userIdsQuery(userIds) })}`,
      `urlaubsplaner-${from}-${to}.csv`,
    ),
  downloadVacationPlannerPdf: (from: string, to: string, userIds?: number[] | null) =>
    downloadFile(
      `/api/hr/reports/vacation-planner.pdf?${reportQuery({ from, to, user_ids: userIdsQuery(userIds) })}`,
      `urlaubsplaner-${from}-${to}.pdf`,
    ),
  downloadMonthBalancesCsv: (month: string, asOf: string, userIds?: number[] | null) =>
    downloadFile(
      `/api/hr/reports/month-balances.csv?${reportQuery({ month, as_of: asOf, user_ids: userIdsQuery(userIds) })}`,
      `salden-${month}-stichtag-${asOf}.csv`,
    ),
  downloadMonthBalancesPdf: (month: string, asOf: string, userIds?: number[] | null) =>
    downloadFile(
      `/api/hr/reports/month-balances.pdf?${reportQuery({ month, as_of: asOf, user_ids: userIdsQuery(userIds) })}`,
      `salden-${month}-stichtag-${asOf}.pdf`,
    ),
  downloadJubileesCsv: (year: number, half: number, userIds?: number[] | null) =>
    downloadFile(
      `/api/hr/reports/jubilees.csv?${reportQuery({ year, half, user_ids: userIdsQuery(userIds) })}`,
      `jubilaeen-${year}-hj${half}.csv`,
    ),
  downloadJubileesPdf: (year: number, half: number, userIds?: number[] | null) =>
    downloadFile(
      `/api/hr/reports/jubilees.pdf?${reportQuery({ year, half, user_ids: userIdsQuery(userIds) })}`,
      `jubilaeen-${year}-hj${half}.pdf`,
    ),
  downloadNightHoursCsv: (month: string, userIds?: number[] | null) =>
    downloadFile(`/api/hr/reports/night-hours.csv?${reportQuery({ month, user_ids: userIdsQuery(userIds) })}`, `lohnarten-${month}.csv`),
  downloadNightHoursPdf: (month: string, userIds?: number[] | null) =>
    downloadFile(`/api/hr/reports/night-hours.pdf?${reportQuery({ month, user_ids: userIdsQuery(userIds) })}`, `lohnarten-${month}.pdf`),
  downloadJournalPdf: (month: string, userIds?: number[] | null) =>
    downloadFile(
      `/api/hr/reports/journal.pdf?${reportQuery({ month, user_ids: userIdsQuery(userIds) })}`,
      `journale-${month}.pdf`,
    ),
  sendJournalMails: (month: string, userIds?: number[] | null) =>
    request<{ sent: number; skipped_no_flag: number; skipped_no_email: number; failed: { display_name: string; error: string }[] }>(
      "/api/hr/reports/journal/mail",
      { method: "POST", body: JSON.stringify({ month, user_ids: userIds ?? null }) },
    ),
  updateStatus: () => request<UpdateStatus>("/api/hr/update/status"),
  checkUpdate: () => request<UpdateStatus>("/api/hr/update/check", { method: "POST" }),
  applyUpdate: () => request<UpdateStatus>("/api/hr/update/apply", { method: "POST" }),
};
