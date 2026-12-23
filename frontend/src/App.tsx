import type { ReactNode } from "react";
import { Navigate, Outlet, RouterProvider, createBrowserRouter, useLocation } from "react-router-dom";
import { AuthProvider, useAuth } from "./auth";
import Layout from "./components/Layout";
import HrClosings from "./pages/HrClosings";
import HrDay from "./pages/HrDay";
import HrPlausibility from "./pages/HrPlausibility";
import HrUserMonth from "./pages/HrUserMonth";
import HrUsers from "./pages/HrUsers";
import HrVacationPlanner from "./pages/HrVacationPlanner";
import ReportBalances from "./pages/ReportBalances";
import ReportJournal from "./pages/ReportJournal";
import ReportJubilees from "./pages/ReportJubilees";
import ReportNightHours from "./pages/ReportNightHours";
import ReportSickDays from "./pages/ReportSickDays";
import ReportVacation from "./pages/ReportVacation";
import Reports from "./pages/Reports";
import Account from "./pages/Account";
import ForgotPassword from "./pages/ForgotPassword";
import Login from "./pages/Login";
import SecuritySetup from "./pages/SecuritySetup";
import SetPassword from "./pages/SetPassword";
import Settings from "./pages/Settings";
import Stamp from "./pages/Stamp";
import Times from "./pages/Times";
import HrVacationRequests from "./pages/HrVacationRequests";
import MyVacation from "./pages/MyVacation";
import { ThemeProvider } from "./theme";

function Guard({ children }: { children: ReactNode }) {
  const { user, loading } = useAuth();
  const location = useLocation();
  if (loading) {
    return <div className="p-8 text-muted">Laden …</div>;
  }
  if (!user) return <Navigate to="/login" replace />;
  if (user.security_setup_required === "password" && location.pathname !== "/konto") {
    return <Navigate to="/konto" replace />;
  }
  if (user.security_setup_required && user.security_setup_required !== "password") {
    return <Navigate to="/sicherheit-einrichten" replace />;
  }
  return <>{children}</>;
}

function HrGuard() {
  const { user } = useAuth();
  if (!user || !["hr", "admin", "supervisor"].includes(user.role)) {
    return <Navigate to="/" replace />;
  }
  return <Outlet />;
}

function HrFullGuard() {
  const { user } = useAuth();
  if (!user || !["hr", "admin"].includes(user.role)) {
    return <Navigate to="/" replace />;
  }
  return <Outlet />;
}

function AdminGuard() {
  const { user } = useAuth();
  if (!user || user.role !== "admin") {
    return <Navigate to="/" replace />;
  }
  return <Outlet />;
}

function AppShell() {
  return (
    <Guard>
      <Layout />
    </Guard>
  );
}

const router = createBrowserRouter([
  { path: "/login", element: <Login /> },
  { path: "/passwort-vergessen", element: <ForgotPassword /> },
  { path: "/passwort-setzen", element: <SetPassword /> },
  { path: "/sicherheit-einrichten", element: <SecuritySetup /> },
  {
    path: "/",
    element: <AppShell />,
    children: [
      { index: true, element: <Stamp /> },
      { path: "zeiten", element: <Times /> },
      { path: "mein-urlaub", element: <MyVacation /> },
      { path: "konto", element: <Account /> },
      {
        element: <HrGuard />,
        children: [
          { path: "pruefung", element: <HrPlausibility /> },
          { path: "personal", element: <HrUsers /> },
          { path: "personal/:id", element: <HrUserMonth /> },
          { path: "personal/:id/tag/:date", element: <HrDay /> },
          {
            element: <HrFullGuard />,
            children: [
              { path: "urlaub", element: <HrVacationPlanner /> },
              { path: "auswertungen", element: <Reports /> },
              { path: "auswertungen/krankheit", element: <ReportSickDays /> },
              { path: "auswertungen/urlaub", element: <ReportVacation /> },
              { path: "auswertungen/salden", element: <ReportBalances /> },
              { path: "auswertungen/jubilaeen", element: <ReportJubilees /> },
              { path: "auswertungen/lohnarten", element: <ReportNightHours /> },
              { path: "auswertungen/nacht", element: <Navigate to="/auswertungen/lohnarten" replace /> },
              { path: "auswertungen/journal", element: <ReportJournal /> },
            ],
          },
          { path: "urlaubsantraege", element: <HrVacationRequests /> },
          { path: "einstellungen", element: <Settings /> },
          // Frühere Adressen, zum Beispiel aus Lesezeichen.
          { path: "modelle", element: <Navigate to="/einstellungen?tab=modelle" replace /> },
          { path: "abteilungen", element: <Navigate to="/einstellungen?tab=abteilungen" replace /> },
          { path: "feiertage", element: <Navigate to="/einstellungen?tab=feiertage" replace /> },
        ],
      },
      {
        element: <AdminGuard />,
        children: [
          { path: "abschluesse", element: <HrClosings /> },
        ],
      },
    ],
  },
]);

export default function App() {
  return (
    <ThemeProvider>
      <AuthProvider>
        <RouterProvider router={router} />
      </AuthProvider>
    </ThemeProvider>
  );
}
