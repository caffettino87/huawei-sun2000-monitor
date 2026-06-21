#!/usr/bin/env bash
# Installa il monitor Huawei SUN2000 (poller Modbus + watchdog + WebUI) come servizi systemd.
set -euo pipefail
[ "$(id -u)" -eq 0 ] || { echo "Esegui come root (sudo ./install.sh)"; exit 1; }
HERE="$(cd "$(dirname "$0")" && pwd)"
DEST=/opt/huawei-sun2000-monitor

mkdir -p "$DEST"
cp -r "$HERE/modbus" "$HERE/web" "$DEST/"
chmod +x "$DEST/modbus/meter_watchdog.sh"

# venv per il poller (la libreria huawei-solar)
if [ ! -d "$DEST/.venv" ]; then
  python3 -m venv "$DEST/.venv"
fi
"$DEST/.venv/bin/pip" install --upgrade pip >/dev/null
"$DEST/.venv/bin/pip" install -r "$HERE/requirements.txt"

# config
if [ ! -f /etc/default/huawei-monitor ]; then
  cp "$HERE/config/huawei-monitor.env.example" /etc/default/huawei-monitor
  echo ">> Creato /etc/default/huawei-monitor — EDITA HUAWEI_IFACE e HUAWEI_AP_CONN!"
else
  echo ">> /etc/default/huawei-monitor gia' presente: lasciato invariato."
fi

mkdir -p /run/huawei

# unit systemd
cp "$HERE"/systemd/*.service "$HERE"/systemd/*.timer /etc/systemd/system/
systemctl daemon-reload

echo
echo "Fatto. Prima di avviare, modifica /etc/default/huawei-monitor (interfaccia WiFi + SSID inverter)."
echo "Poi:"
echo "  systemctl enable --now huawei_meter.service huawei_web.service"
echo "  systemctl enable --now huawei_meter_watchdog.timer"
echo "WebUI: http://<host>:18090/"
