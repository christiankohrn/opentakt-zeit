import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { api } from "../api";
import { useAuth } from "../auth";

/** Hinweis nur für Admins, solange „Abrechnung ab“ leer ist und jemand deshalb keinen Gesamtsaldo sieht. */
export default function LedgerHint({ className = "mt-3" }: { className?: string }) {
  const { user } = useAuth();
  const isAdmin = user?.role === "admin";
  const [missing, setMissing] = useState(0);

  useEffect(() => {
    if (!isAdmin) return;
    void api
      .orgSettings()
      .then((settings) => setMissing(settings.ledger_missing_for))
      .catch(() => undefined);
  }, [isAdmin]);

  if (!isAdmin || !missing) return null;
  return (
    <div className={`${className} rounded-2xl border border-line bg-card p-4 text-sm`}>
      <p className="font-medium">Stichtag für die Abrechnung fehlt</p>
      <p className="mt-1 text-muted">
        Ohne ihn zählt das Zeitkonto ab dem Eintritt, auch für die Jahre vor der Einführung.{" "}
        {missing === 1 ? "Eine Person sieht" : `${missing} Personen sehen`} deshalb keinen Gesamtsaldo.
      </p>
      <Link to="/einstellungen?tab=abrechnung" className="mt-2 inline-block text-present">
        Stichtag eintragen
      </Link>
    </div>
  );
}
