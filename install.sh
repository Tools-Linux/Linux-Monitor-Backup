#!/usr/bin/env bash
set -euo pipefail

APP="linux-monitor-backup"
REPO="https://github.com/Tools-Linux/Linux-Monitor-Backup.git"
RELEASE_API="https://api.github.com/repos/Tools-Linux/Linux-Monitor-Backup/releases/latest"
SOURCE_DIR="/opt/linux-monitor-backup-src"
APP_DIR="/opt/linux-monitor-backup"
BIN="/usr/local/bin/${APP}"
CONFIG_DIR="/etc/linux-monitor-backup"
SERVICE="/etc/systemd/system/linux-monitor-backup.service"
TIMER="/etc/systemd/system/linux-monitor-backup.timer"

GREEN='\033[0;32m'
YELLOW='\033[1;33m'
RED='\033[0;31m'
NC='\033[0m'

info() { printf "${GREEN}[OK]${NC} %s\n" "$*"; }
warn() { printf "${YELLOW}[INFO]${NC} %s\n" "$*"; }
fail() { printf "${RED}[ERREUR]${NC} %s\n" "$*" >&2; exit 1; }

[[ "${EUID}" -eq 0 ]] || fail "Lancez l'installation avec sudo ou en root."

ACTION="${1:-install}"
case "$ACTION" in
  install|update|uninstall) ;;
  -h|--help|help)
    echo "Usage: sudo bash install.sh [install|update|uninstall]"
    exit 0
    ;;
  *) fail "Action inconnue : ${ACTION}" ;;
esac

if [[ "$ACTION" == "uninstall" ]]; then
  systemctl disable --now linux-monitor-backup.timer 2>/dev/null || true
  rm -f "$SERVICE" "$TIMER" "$BIN"
  systemctl daemon-reload 2>/dev/null || true
  rm -rf "$APP_DIR" "$SOURCE_DIR"
  info "Module supprimé. Configuration et archives conservées."
  exit 0
fi

command -v apt-get >/dev/null 2>&1 || fail "Cette version nécessite Debian/Ubuntu avec apt-get."
export DEBIAN_FRONTEND=noninteractive
apt-get update -qq
apt-get install -y -qq ca-certificates curl git python3 tar gzip

RELEASE_TAG="$(curl -fsSL -H 'Accept: application/vnd.github+json' "$RELEASE_API" |
  python3 -c 'import json,sys; print(json.load(sys.stdin).get("tag_name", ""))')" ||
  fail "Impossible de récupérer la dernière Release publiée sur GitHub."
[[ "$RELEASE_TAG" =~ ^v?[0-9]+\.[0-9]+\.[0-9]+([+-][0-9A-Za-z.-]+)?$ ]] ||
  fail "La dernière Release GitHub ne possède pas de tag de version valide."

if [[ ! -d "$SOURCE_DIR/.git" ]]; then
  [[ ! -e "$SOURCE_DIR" ]] || fail "Le dossier ${SOURCE_DIR} existe mais ne contient pas le dépôt Git attendu."
  git clone --branch "$RELEASE_TAG" --depth 1 "$REPO" "$SOURCE_DIR"
else
  git -C "$SOURCE_DIR" fetch --tags --force --prune origin
  git -C "$SOURCE_DIR" checkout --force "tags/${RELEASE_TAG}"
fi
[[ -f "${SOURCE_DIR}/backup_manager.py" ]] || fail "Sources du module introuvables dans ${SOURCE_DIR}."

mkdir -p "$APP_DIR" "$CONFIG_DIR"
install -m 0755 "${SOURCE_DIR}/backup_manager.py" "${APP_DIR}/backup_manager.py"
printf '#!/usr/bin/env bash\nexec /usr/bin/python3 "%s/backup_manager.py" "$@"\n' "$APP_DIR" > "$BIN"
chmod 0755 "$BIN"

if [[ ! -f "${CONFIG_DIR}/config.json" ]]; then
  "$BIN" init
  chmod 0600 "${CONFIG_DIR}/config.json"
fi

VERSION="$RELEASE_TAG"
printf '%s\n' "$VERSION" > "${APP_DIR}/version.txt"
chmod 0600 "${CONFIG_DIR}/config.json"

cat > "$SERVICE" <<EOF
[Unit]
Description=Linux-Monitor scheduled backup
After=local-fs.target

[Service]
Type=oneshot
ExecStart=${BIN} backup
User=root
Group=root
UMask=0077
EOF

cat > "$TIMER" <<EOF
[Unit]
Description=Schedule Linux-Monitor backups

[Timer]
OnCalendar=*-*-* 02:00:00
Persistent=true
RandomizedDelaySec=15m
Unit=linux-monitor-backup.service

[Install]
WantedBy=timers.target
EOF

if [[ -d /run/systemd/system ]]; then
  systemctl daemon-reload
  AUTO_ENABLED="$("$BIN" config | python3 -c 'import json,sys; print("true" if json.load(sys.stdin).get("enabled", True) else "false")')"
  if [[ "$AUTO_ENABLED" == "true" ]]; then
    systemctl enable --now linux-monitor-backup.timer
    info "Planificateur systemd activé."
  else
    systemctl disable --now linux-monitor-backup.timer
    info "Planificateur systemd désactivé selon la configuration."
  fi
else
  warn "systemd indisponible : planification automatique non activée."
fi

info "Linux-Monitor Backup ${VERSION} installé."
info "Commande : sudo linux-monitor-backup backup"
