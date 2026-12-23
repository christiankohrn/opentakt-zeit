#!/bin/bash
set -euo pipefail
# Aktualisiert eine laufende Installation. Als root bzw. per sudo laufen lassen.
#
# Manuell (Code wurde vorher per rsync nach /opt/zeiterfassung kopiert):
#   sudo /opt/zeiterfassung/deploy/update.sh
# Aus der Weboberfläche (GitHub ist die Quelle, systemd-Path-Unit ruft auf):
#   update.sh --from-web   (klont, kopiert, startet sich als --continue-from-web neu)
APP_ROOT=/opt/zeiterfassung
DATA=/var/lib/zeiterfassung
export DATA
STAMP=$(date -u +%Y%m%dT%H%M%SZ)
MODE="${1:-}"

# shellcheck source=deploy/common.sh
source "$(cd "$(dirname "$0")" && pwd)/common.sh"

LOG="$DATA/update.log"
# Klon, Commit-Angaben und Sperre liegen dort, wo nur root schreiben darf.
# In $DATA schreibt dieses Skript ausschließlich als Dienstbenutzer (as_app).
WORKBASE=/var/lib/zeiterfassung-update
META="$WORKBASE/meta.json"
LOCK=/run/zeiterfassung-update.lock
# Ablageorte der Skriptversion davor. Nur für das eine Update, dessen erste
# Phase noch mit dem alten Skript lief.
OLD_META="$DATA/.update-meta.json"
OLD_LOCK="$DATA/update.lock"

if [ "$(id -u)" -ne 0 ]; then
  echo "Bitte als root bzw. mit sudo starten." >&2
  exit 1
fi
install -d -m 700 -o root -g root "$WORKBASE"

# --from-web übergibt per exec an --continue-from-web. Die Sperre bleibt liegen,
# der zweite Prozess übernimmt sie (kein zweites mkdir, sonst bricht er ab).
if [ "$MODE" = "--continue-from-web" ]; then
  if [ ! -d "$LOCK" ]; then
    if [ -d "$OLD_LOCK" ] && [ ! -L "$OLD_LOCK" ] && mkdir "$LOCK" 2>/dev/null; then
      rmdir "$OLD_LOCK" 2>/dev/null || true
    else
      echo "Update-Sperre fehlt. Abbruch." >&2
      update_state failed "Update-Sperre fehlt."
      exit 1
    fi
  fi
elif ! mkdir "$LOCK" 2>/dev/null; then
  echo "Ein Update läuft bereits. Abbruch."
  exit 0
fi
trap 'rmdir "$LOCK" 2>/dev/null || true' EXIT

# Das Protokoll schreibt der Dienstbenutzer. Die zweite Phase
# (--continue-from-web) erbt die Ausgabe der ersten und hängt so an.
if [ "$MODE" != "--continue-from-web" ]; then
  as_app sh -c 'rm -f "$1" && : >"$1"' sh "$LOG" || true
  exec > >(cd / && exec runuser -u "$APP_USER" -- tee -a "$LOG") 2>&1
fi

fail() {
  echo "FEHLER: $1" >&2
  update_state failed "$1"
  exit 1
}

if [ "$MODE" = "--from-web" ]; then
  rm -f "$DATA/update.request"
  update_state running
  echo "==> Klone von GitHub ($STAMP)"
  rm -rf "$WORKBASE"/src.*
  WORK=$(mktemp -d "$WORKBASE/src.XXXXXX")
  # rsync überträgt die Rechte des Quellordners auf $APP_ROOT. Mit den 700 von
  # mktemp käme der Dienst nicht mehr an seinen Code.
  chmod 755 "$WORK"
  GIT_URL="${GIT_URL:-https://github.com/christiankohrn/opentakt-zeit.git}"
  git clone --depth 1 "$GIT_URL" "$WORK" || fail "GitHub-Klon ist fehlgeschlagen."
  git_meta_json "$WORK" >"$META" || fail "Commit konnte nicht gelesen werden."
  rsync -a --delete \
    --exclude '.git' \
    --exclude 'node_modules' \
    --exclude '.venv' \
    --exclude 'backend/.venv' \
    --exclude 'frontend/node_modules' \
    --exclude 'frontend/dist' \
    --exclude 'data' \
    --exclude 'venv' \
    --exclude 'lib' \
    "$WORK"/ "$APP_ROOT"/
  rm -rf "$WORK"
  chmod a+x "$APP_ROOT/deploy/"*.sh
  echo "==> Code synchron, starte neue Version"
  exec bash "$APP_ROOT/deploy/update.sh" --continue-from-web
fi

FROM_WEB=0
if [ "$MODE" = "--continue-from-web" ]; then
  FROM_WEB=1
fi

if [ "$MODE" != "" ] && [ "$MODE" != "--continue-from-web" ]; then
  echo "Unbekannte Option: $MODE" >&2
  exit 1
fi

# rsync as root leaves the tree root-owned; pip and npm run as deploy.
chown -R deploy:zeiterfassung "$APP_ROOT"
chmod a+x "$APP_ROOT/deploy/"*.sh

ensure_datafox_secret
ensure_esp_terminal_secret
ensure_terminal_http

if [ -f "$DATA/app.db" ]; then
  adopt_data_dir backups backups/pre-update
  as_app sh -c 'umask 077 && mkdir -p "$1" && sqlite3 "$2" ".backup \"$1/$3\""' \
    sh "$DATA/backups/pre-update" "$DATA/app.db" "app-$STAMP.db" \
    || fail "Datenbank-Backup ist fehlgeschlagen."
fi

if [ -x "$APP_ROOT/venv/bin/pip" ]; then
  sudo -u deploy "$APP_ROOT/venv/bin/pip" install -r "$APP_ROOT/backend/requirements.txt" \
    || fail "pip install ist fehlgeschlagen."
fi
if ! command -v npm >/dev/null 2>&1; then
  echo "npm fehlt — Frontend wird nicht gebaut" >&2
elif [ -f "$APP_ROOT/frontend/package.json" ]; then
  cd "$APP_ROOT/frontend"
  sudo -u deploy npm install || fail "npm install ist fehlgeschlagen."
  sudo -u deploy npm run build || fail "Frontend-Build ist fehlgeschlagen."
fi

install -m 644 "$APP_ROOT/deploy/zeiterfassung-backup.service" /etc/systemd/system/zeiterfassung-backup.service
install -m 644 "$APP_ROOT/deploy/zeiterfassung-backup.timer" /etc/systemd/system/zeiterfassung-backup.timer
install_update_units
systemctl daemon-reload
systemctl enable --now zeiterfassung-backup.timer

# Installierten Stand festhalten: aus dem Web-Klon oder, manuell, aus /tmp.
META_COMMIT=""
META_DATE=""
META_MSG=""
if [ "$FROM_WEB" = "1" ]; then
  if [ -f "$META" ]; then
    eval "$(meta_shell_vars <"$META")"
  else
    eval "$(as_app timeout 5 cat "$OLD_META" 2>/dev/null | meta_shell_vars)"
  fi
  rm -f "$META" "$OLD_META"
  if [ -n "$META_COMMIT" ]; then
    write_version_json "$META_COMMIT" "$META_DATE" "$META_MSG"
  fi
elif [ -d "/tmp/opentakt-zeit/.git" ]; then
  write_version_from_dir /tmp/opentakt-zeit
fi

systemctl restart zeiterfassung
if wait_health "http://127.0.0.1:8000/api/health"; then
  update_state done "" "$META_COMMIT"
  echo "Update $STAMP fertig"
else
  fail "Der Dienst startet nach dem Update nicht."
fi
