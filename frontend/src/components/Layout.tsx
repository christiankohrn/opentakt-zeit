import { useEffect, useState, type ReactNode } from "react";
import { NavLink, Outlet, useLocation, useNavigate } from "react-router-dom";
import { api } from "../api";
import { useAuth } from "../auth";
import ConfirmDialog from "./ConfirmDialog";
import {
  IconAlert,
  IconCalendar,
  IconChart,
  IconClock,
  IconGear,
  IconLock,
  IconLogout,
  IconMoon,
  IconMore,
  IconPlanner,
  IconSun,
  IconUser,
  IconUsers,
} from "./Icons";
import { VACATION_EVENT } from "../live";
import { useTheme } from "../theme";

function initials(name: string | undefined, fallback: string | undefined) {
  const parts = (name ?? "").trim().split(/\s+/).filter(Boolean);
  if (parts.length >= 2) return (parts[0][0] + parts[parts.length - 1][0]).toUpperCase();
  if (parts.length === 1) return parts[0].slice(0, 2).toUpperCase();
  const fb = (fallback ?? "").trim();
  return fb ? fb.slice(0, 2).toUpperCase() : "?";
}

type NavItem = {
  to: string;
  label: string;
  short?: string;
  icon: (props: { className?: string }) => ReactNode;
  end?: boolean;
  badge?: number;
};

const BOTTOM_ITEM =
  "relative flex min-w-0 flex-1 flex-col items-center gap-0.5 rounded-xl px-1 py-2.5 text-center text-xs font-semibold leading-tight";

function bottomClass(active: boolean) {
  return `${BOTTOM_ITEM} ${active ? "bg-primary text-white shadow-sm" : "text-white/80"}`;
}

function sideClass(active: boolean) {
  return `flex items-center gap-3 rounded-xl px-3 py-2.5 text-sm font-medium ${
    active ? "bg-primary text-white" : "text-white/80 hover:bg-white/10"
  }`;
}

function Badge({ count, className = "" }: { count?: number; className?: string }) {
  if (!count) return null;
  return (
    <span
      className={`min-w-5 rounded-full bg-alert px-1.5 text-center text-xs font-semibold leading-5 text-white ${className}`}
      aria-label={`${count} offen`}
    >
      {count}
    </span>
  );
}

export default function Layout() {
  const { user, setUser, orgName } = useAuth();
  const nav = useNavigate();
  const hr = user && ["hr", "admin", "supervisor"].includes(user.role);
  const hrFull = user && ["hr", "admin"].includes(user.role);
  const admin = user?.role === "admin";
  const { dark, cycle, theme } = useTheme();
  const [logoutConfirm, setLogoutConfirm] = useState(false);
  const [logoutBusy, setLogoutBusy] = useState(false);
  const location = useLocation();
  const [moreOpen, setMoreOpen] = useState(false);
  const [openRequests, setOpenRequests] = useState(0);

  useEffect(() => {
    setMoreOpen(false);
    if (!hr) return;
    void api
      .vacationRequestCount()
      .then((r) => setOpenRequests(r.open))
      .catch(() => undefined);
  }, [hr, location.pathname]);

  useEffect(() => {
    if (!hr) return;
    const onChange = () => void api.vacationRequestCount().then((r) => setOpenRequests(r.open)).catch(() => undefined);
    window.addEventListener(VACATION_EVENT, onChange);
    return () => window.removeEventListener(VACATION_EVENT, onChange);
  }, [hr]);

  useEffect(() => {
    if (!moreOpen) return;
    const onKey = (e: KeyboardEvent) => {
      if (e.key === "Escape") setMoreOpen(false);
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [moreOpen]);

  async function logout() {
    setLogoutBusy(true);
    try {
      await api.logout();
      setUser(null);
      nav("/login");
    } finally {
      setLogoutBusy(false);
      setLogoutConfirm(false);
    }
  }

  const stamp: NavItem = { to: "/", label: "Stempeln", icon: IconClock, end: true };
  const times: NavItem = { to: "/zeiten", label: "Meine Zeiten", short: "Zeiten", icon: IconCalendar };
  const vacation: NavItem = { to: "/mein-urlaub", label: "Mein Urlaub", short: "Urlaub", icon: IconSun };
  const check: NavItem = { to: "/pruefung", label: "Prüfung", icon: IconAlert };
  const people: NavItem = { to: "/personal", label: "Personal", icon: IconUsers };
  const planner: NavItem = hrFull
    ? { to: "/urlaub", label: "Urlaubsplaner", short: "Planer", icon: IconPlanner, badge: openRequests }
    : { to: "/urlaubsantraege", label: "Urlaubsanträge", short: "Anträge", icon: IconPlanner, badge: openRequests };
  const own = [stamp, times, vacation];
  const manage = hr
    ? [
        check,
        people,
        planner,
        ...(hrFull ? [{ to: "/auswertungen", label: "Auswertungen", icon: IconChart }] : []),
        ...(admin ? [{ to: "/abschluesse", label: "Abschlüsse", icon: IconLock }] : []),
        { to: "/einstellungen", label: "Einstellungen", icon: IconGear },
      ]
    : [];
  // Auf dem Handy passen fünf Felder. Der Rest steht unter „Mehr“.
  const bottom = hr ? [stamp, check, people, planner] : own;
  const more = hr ? [times, vacation, ...manage.slice(3)] : [];
  const moreActive = more.some((item) => location.pathname.startsWith(item.to));

  const sideLink = (item: NavItem) => (
    <NavLink key={item.to} to={item.to} end={item.end} className={({ isActive }) => sideClass(isActive)}>
      <item.icon className="h-5 w-5 shrink-0" />
      <span className="flex-1">{item.label}</span>
      <Badge count={item.badge} />
    </NavLink>
  );

  return (
    <div className="min-h-dvh lg:flex">
      <aside className="hidden print:hidden lg:sticky lg:top-0 lg:flex lg:h-dvh lg:w-56 lg:shrink-0 lg:flex-col lg:self-start bg-nav text-white">
        <div className="px-4 pt-6 pb-4">
          <p className="text-sm font-medium leading-tight">{orgName}</p>
          <p className="mt-1 text-sm font-medium">{user?.display_name}</p>
        </div>
        <nav className="flex min-h-0 flex-1 flex-col gap-1 overflow-y-auto px-3" aria-label="Hauptmenü">
          {own.map(sideLink)}
          {manage.length ? <p className="px-3 pt-4 pb-1 text-xs font-medium text-white/60">Verwaltung</p> : null}
          {manage.map(sideLink)}
        </nav>
        <div className="mt-auto shrink-0 px-3">
          <NavLink to="/konto" className={({ isActive }) => sideClass(isActive)}>
            <IconUser className="h-5 w-5 shrink-0" />
            Mein Konto
          </NavLink>
          <div className="flex items-center gap-3 px-1 py-4">
            <button
              type="button"
              onClick={cycle}
              className="rounded-full border border-white/20 p-2 text-white/80 hover:bg-white/10"
              title={theme === "system" ? "System" : theme === "light" ? "Hell" : "Dunkel"}
            >
              {dark ? <IconSun className="h-5 w-5" /> : <IconMoon className="h-5 w-5" />}
            </button>
            <button type="button" onClick={() => setLogoutConfirm(true)} className="text-sm text-white/70 hover:text-white">
              Abmelden
            </button>
          </div>
        </div>
      </aside>
      <div className="mx-auto flex min-h-dvh w-full min-w-0 max-w-lg flex-col pb-[env(safe-area-inset-bottom)] sm:max-w-none lg:mx-0 lg:min-h-0 lg:flex-1">
        <header className="flex items-center justify-between gap-3 px-5 pt-[max(1.25rem,env(safe-area-inset-top))] pb-2 print:hidden lg:hidden">
          <div className="min-w-0 flex-1">
            <p className="truncate text-xs font-medium text-muted">{orgName}</p>
            <p className="truncate text-sm text-ink">{user?.display_name}</p>
          </div>
          <div className="flex shrink-0 items-center gap-2">
            <button
              type="button"
              onClick={cycle}
              className="flex h-10 w-10 items-center justify-center rounded-full border border-line text-present"
              title={theme === "system" ? "System" : theme === "light" ? "Hell" : "Dunkel"}
              aria-label="Farbmodus wechseln"
            >
              {dark ? <IconSun className="h-5 w-5" /> : <IconMoon className="h-5 w-5" />}
            </button>
            <NavLink
              to="/konto"
              title="Konto"
              aria-label={`Konto von ${user?.display_name ?? "mir"}`}
              className={({ isActive }) =>
                `flex h-10 w-10 items-center justify-center rounded-full text-sm font-bold ${
                  isActive ? "bg-primary text-white outline outline-2 outline-offset-2 outline-present" : "bg-primary text-white"
                }`
              }
            >
              {initials(user?.display_name, user?.username)}
            </NavLink>
            <button
              type="button"
              onClick={() => setLogoutConfirm(true)}
              className="flex h-10 w-10 items-center justify-center rounded-full border border-line text-present"
              title="Abmelden"
              aria-label="Abmelden"
            >
              <IconLogout className="h-5 w-5" />
            </button>
          </div>
        </header>
        <main className="min-w-0 flex-1 px-5 pb-28 lg:px-8 lg:py-6 lg:pb-8 xl:px-10 print:px-0 print:pb-0">
          <Outlet />
        </main>
        <nav
          aria-label="Hauptmenü"
          className="fixed inset-x-0 bottom-0 z-20 bg-nav text-white shadow-[0_-12px_28px_rgba(0,34,70,0.35)] print:hidden lg:hidden"
        >
          <div className="mx-auto flex w-full max-w-3xl gap-1 px-2 pb-[max(0.6rem,env(safe-area-inset-bottom))] pt-2">
            {bottom.map((item) => (
              <NavLink
                key={item.to}
                to={item.to}
                end={item.end}
                className={({ isActive }) => bottomClass(isActive && !moreOpen)}
              >
                <item.icon className="h-6 w-6 shrink-0" />
                <span className="max-w-full truncate">{item.short ?? item.label}</span>
                <Badge count={item.badge} className="absolute top-1 left-1/2 ml-1.5" />
              </NavLink>
            ))}
            {more.length ? (
              <button
                type="button"
                aria-expanded={moreOpen}
                aria-controls="nav-more"
                onClick={() => setMoreOpen((open) => !open)}
                className={bottomClass(moreActive || moreOpen)}
              >
                <IconMore className="h-6 w-6 shrink-0" />
                <span className="text-xs font-semibold leading-tight">Mehr</span>
              </button>
            ) : null}
          </div>
        </nav>
        {moreOpen ? (
          <div className="fixed inset-0 z-10 bg-black/40 print:hidden lg:hidden" onClick={() => setMoreOpen(false)}>
            <div
              id="nav-more"
              className="absolute inset-x-0 bottom-0 rounded-t-2xl bg-card px-4 pt-4 pb-[calc(6rem+env(safe-area-inset-bottom))]"
              onClick={(e) => e.stopPropagation()}
            >
              <ul className="mx-auto max-w-3xl divide-y divide-line">
                {more.map((item) => (
                  <li key={item.to}>
                    <NavLink
                      to={item.to}
                      onClick={() => setMoreOpen(false)}
                      className={({ isActive }) =>
                        `flex items-center gap-3 px-2 py-3.5 ${isActive ? "font-medium text-present" : "text-ink"}`
                      }
                    >
                      <item.icon className="h-5 w-5 shrink-0" />
                      {item.label}
                    </NavLink>
                  </li>
                ))}
              </ul>
            </div>
          </div>
        ) : null}
      </div>
      {logoutConfirm ? (
        <ConfirmDialog
          title="Wirklich abmelden?"
          body="Die Sitzung auf diesem Gerät wird beendet. Zum Stempeln musst du dich danach neu anmelden."
          confirmLabel={logoutBusy ? "Abmelden …" : "Abmelden"}
          busy={logoutBusy}
          onCancel={() => setLogoutConfirm(false)}
          onConfirm={() => void logout()}
        />
      ) : null}
    </div>
  );
}
