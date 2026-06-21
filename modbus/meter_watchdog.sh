#!/usr/bin/env bash
# Auto-riparazione del meter Huawei (live Modbus via AP interno inverter).
#
# Se il dato in meter_live.json e' fermo (poller bloccato o WiFi inverter caduta):
#   1) se manca l'IP 192.168.200.x sull'interfaccia -> riaggancia l'AP SUN2000;
#   2) se la rete c'e' ma il dato resta vecchio -> riavvia il poller.
# Se l'inverter e' proprio spento (AP assente, nessun IP ottenibile) non fa
# nulla di distruttivo: ritenta al giro successivo del timer.
#
# Config via env (vedi config/huawei-monitor.env.example):
#   HUAWEI_IFACE   nome interfaccia WiFi connessa all'AP dell'inverter
#   HUAWEI_AP_CONN nome connessione NetworkManager dell'AP (SSID SUN2000-XXXX)
#   HUAWEI_METER_JSON  percorso dello snapshot JSON
#   HUAWEI_MAX_AGE secondi oltre i quali il dato e' "fermo"
set -u

IFACE="${HUAWEI_IFACE:-wlxYOURMACHERE}"
CONN="${HUAWEI_AP_CONN:-SUN2000-XXXXXXXXXX}"
JSON="${HUAWEI_METER_JSON:-/run/huawei/meter_live.json}"
MAX_AGE="${HUAWEI_MAX_AGE:-90}"   # secondi: oltre questo il dato e' considerato fermo
POLLER_UNIT="${HUAWEI_POLLER_UNIT:-huawei_meter.service}"

now=$(date +%s)
ts=$(python3 - "$JSON" <<'PY' 2>/dev/null
import json, sys
try:
    print(int(json.load(open(sys.argv[1]))["ts"]))
except Exception:
    print(0)
PY
)
age=$(( now - ts ))
have_ip=$(ip -4 -o addr show "$IFACE" 2>/dev/null | grep -c '192\.168\.200\.')

# Tutto a posto: dato fresco e link inverter presente.
if [ "$age" -le "$MAX_AGE" ] && [ "$have_ip" -ge 1 ]; then
    exit 0
fi

if [ "$have_ip" -lt 1 ]; then
    logger -t huawei-meter-wd "link inverter assente (age=${age}s) -> riaggancio AP $CONN"
    nmcli connection up "$CONN" ifname "$IFACE" >/dev/null 2>&1
    sleep 3
    have_ip=$(ip -4 -o addr show "$IFACE" 2>/dev/null | grep -c '192\.168\.200\.')
    if [ "$have_ip" -lt 1 ]; then
        # inverter probabilmente spento/standby: niente da fare ora.
        logger -t huawei-meter-wd "AP inverter non raggiungibile (inverter spento?), ritento dopo"
        exit 0
    fi
fi

# Rete OK ma dato fermo (o appena riagganciata la WiFi): riparti subito.
logger -t huawei-meter-wd "dato fermo (age=${age}s) con rete OK -> restart poller"
systemctl restart "$POLLER_UNIT"
