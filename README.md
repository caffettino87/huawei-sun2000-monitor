# Huawei SUN2000 — Monitor contatore di rete (Modbus live)

Monitor **live** del contatore di rete / inverter **Huawei SUN2000** trifase,
letto **direttamente in Modbus TCP** dall'AP WLAN interno dell'inverter (nessuna
cattura di traffico, nessun cloud). Poller + watchdog di auto-riparazione +
WebUI che mostra import/export, potenze e tensioni per fase, energie e stato
inverter, con aggiornamento ogni 2 s.

## Componenti

| Componente | File | Ruolo |
|---|---|---|
| Poller Modbus | `modbus/meter_poller.py` | Tiene una connessione Modbus TCP all'inverter (`192.168.200.1:6607`), legge i registri ogni `POLL_SEC` e scrive uno snapshot JSON atomico. |
| Watchdog | `modbus/meter_watchdog.sh` | Se il dato è fermo o la WiFi dell'inverter è caduta: riaggancia l'AP (`nmcli`) o riavvia il poller. Mai azioni distruttive se l'inverter è spento. |
| WebUI | `web/app.py` + `web/index.html` | Server HTTP (`:18090`) che serve la pagina ed espone lo snapshot su `/api/meter`. |

```
inverter SUN2000 ──Modbus TCP 6607──► meter_poller.py ──► meter_live.json ──► app.py (/api/meter) ──► index.html
        ▲ WiFi AP SUN2000-XXXX                                   ▲
        └──────────── meter_watchdog.sh (timer 60s) ─────────────┘
```

## Prerequisiti

- Inverter Huawei **SUN2000** con **Modbus TCP abilitato** (app FusionSolar →
  *Impostazioni → Comunicazione → Modbus TCP → Abilita illimitato*).
- Una scheda **WiFi** del server connessa all'AP interno dell'inverter
  (SSID `SUN2000-<seriale>`), così da raggiungere `192.168.200.1`.
- Linux con `systemd`, Python 3, e (per il watchdog) **NetworkManager** (`nmcli`).

> L'inverter accetta **un solo client** Modbus per volta: se usi anche l'app
> FusionSolar in locale o Home Assistant sullo stesso canale, possono escludersi.

## Installazione

```bash
sudo ./install.sh
```

Lo script copia tutto in `/opt/huawei-sun2000-monitor`, crea un venv con
`huawei-solar`, installa gli unit systemd e crea `/etc/default/huawei-monitor`
dal template.

## ⚙️ Cosa editare (importante)

Tutta la configurazione sta in **`/etc/default/huawei-monitor`** (template:
`config/huawei-monitor.env.example`). I due valori che **devi** mettere sono i
**tuoi** e riguardano la WiFi verso l'inverter:

| Variabile | Cos'è | Come ricavarlo |
|---|---|---|
| `HUAWEI_IFACE` | Nome dell'interfaccia WiFi connessa all'AP dell'inverter | `ip -o link` (es. `wlan0` o `wlx<mac>`) |
| `HUAWEI_AP_CONN` | Nome della connessione NetworkManager dell'AP inverter | `nmcli connection show` — è quella con SSID `SUN2000-<seriale>` |

Gli altri sono già a posto per la maggior parte degli impianti:

| Variabile | Default | Note |
|---|---|---|
| `HUAWEI_HOST` / `HUAWEI_PORT` / `HUAWEI_UNIT` | `192.168.200.1` / `6607` / `0` | AP interno standard dei SUN2000. Non usare il lato dongle `:502` (fa RST). |
| `HUAWEI_POLL_SEC` | `2.0` | Intervallo di polling. |
| `HUAWEI_METER_JSON` | `/run/huawei/meter_live.json` | Snapshot condiviso poller→webui. |
| `HUAWEI_WEB_PORT` | `18090` | Porta della WebUI. |
| `HUAWEI_MAX_AGE` | `90` | Secondi oltre i quali il watchdog considera il dato "fermo". |

Dopo aver editato:

```bash
sudo systemctl enable --now huawei_meter.service huawei_web.service
sudo systemctl enable --now huawei_meter_watchdog.timer
```

WebUI: `http://<host>:18090/`

### Connettere il server all'AP dell'inverter (una tantum)

```bash
nmcli device wifi connect "SUN2000-XXXXXXXXXX" password "<password AP inverter>" ifname wlan0
# il nome connessione creato va poi in HUAWEI_AP_CONN
```

La password dell'AP è quella impostata in FusionSolar (di default spesso
`Changeme`, da cambiare).

## API

| Endpoint | Descrizione |
|---|---|
| `GET /` | WebUI |
| `GET /api/meter` | ultimo snapshot Modbus (JSON: potenze, tensioni, correnti, energie, stato inverter, `age_s`) |
| `GET /health` | stato sintetico (`ok`, `age_s`, `error`) |

## Note

- Convenzione potenza contatore: **`+` = immissione/export**, **`−` = prelievo/import**.
- Se vedi `METER OFFLINE` / dato non recente: l'inverter potrebbe essere in
  standby notturno (nessuna irradiazione) o la WiFi è caduta — ci pensa il watchdog.

## Licenza

MIT — vedi [LICENSE](LICENSE).
