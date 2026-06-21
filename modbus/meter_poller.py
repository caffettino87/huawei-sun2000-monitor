#!/usr/bin/env python3
"""
Huawei SUN2000 — poller Modbus LIVE del contatore/rete.

Legge i registri direttamente dall'inverter via Modbus TCP, senza catturare
traffico. Connessione all'AP WLAN interno dell'inverter:

  <HOST>:<PORT>  unit_id=<UNIT>   (default 192.168.200.1:6607, unit 0)

NB: il lato "dongle" dell'inverter (es. 192.168.x.x:502) tipicamente risponde
con un RST: usare l'AP interno 192.168.200.1:6607.

Prerequisiti:
  - Modbus TCP abilitato dall'app FusionSolar;
  - una scheda WiFi connessa all'AP dell'inverter `SUN2000-XXXXXXXXXX`
    (vedi config/huawei-monitor.env.example e il watchdog).

Tiene UNA connessione aperta (l'inverter accetta un solo client) e fa polling
ogni POLL_SEC, scrivendo l'ultimo snapshot in JSON atomico, letto dalla WebUI
(web/app.py -> /api/meter). Su errore riconnette con backoff e mantiene a video
l'ultimo dato buono.

Config via variabili d'ambiente (vedi config/huawei-monitor.env.example):
  HUAWEI_HOST, HUAWEI_PORT, HUAWEI_UNIT, HUAWEI_POLL_SEC, HUAWEI_METER_JSON
"""
import asyncio
import enum
import json
import os
import tempfile
import time

from huawei_solar import create_tcp_client, create_device_instance
from huawei_solar import register_names as RN

HOST = os.environ.get("HUAWEI_HOST", "192.168.200.1")
PORT = int(os.environ.get("HUAWEI_PORT", "6607"))
UNIT = int(os.environ.get("HUAWEI_UNIT", "0"))
POLL_SEC = float(os.environ.get("HUAWEI_POLL_SEC", "2.0"))
OUT = os.environ.get("HUAWEI_METER_JSON", "/run/huawei/meter_live.json")

# registro -> chiave json. Solo registri "veri" (niente EMMA spazzatura).
FIELDS = {
    # contatore / rete
    "POWER_METER_ACTIVE_POWER": "p_grid_w",        # + immissione / - prelievo (conv. Huawei)
    "POWER_METER_REACTIVE_POWER": "q_grid_var",
    "ACTIVE_GRID_POWER_FACTOR": "power_factor",
    "ACTIVE_GRID_FREQUENCY": "freq_hz",
    "ACTIVE_GRID_A_B_VOLTAGE": "v_ab",
    "ACTIVE_GRID_B_C_VOLTAGE": "v_bc",
    "ACTIVE_GRID_C_A_VOLTAGE": "v_ca",
    "ACTIVE_GRID_A_CURRENT": "i_a",
    "ACTIVE_GRID_B_CURRENT": "i_b",
    "ACTIVE_GRID_C_CURRENT": "i_c",
    "ACTIVE_GRID_A_POWER": "p_a",
    "ACTIVE_GRID_B_POWER": "p_b",
    "ACTIVE_GRID_C_POWER": "p_c",
    "GRID_EXPORTED_ENERGY": "e_export_kwh",
    "GRID_ACCUMULATED_ENERGY": "e_import_kwh",
    # inverter (contesto)
    "ACTIVE_POWER": "pv_power_w",
    "INPUT_POWER": "pv_input_w",
    "DEVICE_STATUS": "inv_status",
    "INTERNAL_TEMPERATURE": "inv_temp_c",
    "DAILY_YIELD_ENERGY": "yield_today_kwh",
    "ACCUMULATED_YIELD_ENERGY": "yield_total_kwh",
}
STATIC = {
    "MODEL_NAME": "model",
    "SERIAL_NUMBER": "serial",
    "RATED_POWER": "rated_w",
    "METER_TYPE": "meter_type",
    "METER_STATUS": "meter_status",
}


def write_atomic(path, obj):
    d = os.path.dirname(path)
    os.makedirs(d, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=d, suffix=".tmp")
    try:
        with os.fdopen(fd, "w") as f:
            json.dump(obj, f)
        os.replace(tmp, path)
    except Exception:
        try:
            os.unlink(tmp)
        except OSError:
            pass


async def read_set(dev, mapping):
    out = {}
    for reg, key in mapping.items():
        if not hasattr(RN, reg):
            continue
        try:
            r = await dev.get(getattr(RN, reg))
            v = getattr(r, "value", r)
            # enum (meter_type/status, device_status) -> etichetta leggibile.
            # str(enum) a volte e' "ClassName.MEMBER": in tal caso uso il name.
            if isinstance(v, enum.Enum):
                s = str(v)
                v = v.name.replace("_", " ").title() if s == f"{type(v).__name__}.{v.name}" else s
            elif not (isinstance(v, (int, float, str)) or v is None):
                v = str(v)
            out[key] = v
        except Exception:
            pass
    return out


async def run():
    last_good = None
    backoff = 2
    while True:
        client = None
        try:
            client = create_tcp_client(HOST, PORT, unit_id=UNIT, timeout=10,
                                       wait_after_connect=2.0, wait_between_requests=0.03)
            # cap del connect: senza link WiFi la connect() resterebbe appesa
            # fino al timeout TCP del kernel (~127s) lasciando il dato fermo.
            await asyncio.wait_for(client.connect(), timeout=12)
            dev = await create_device_instance(client)
            static = await read_set(dev, STATIC)
            backoff = 2
            while True:
                t0 = time.time()
                live = await read_set(dev, FIELDS)
                if not live:
                    raise RuntimeError("nessun registro letto")
                snap = {"ok": True, "ts": time.time(),
                        "host": HOST, "port": PORT, "unit": UNIT,
                        **static, **live}
                last_good = snap
                write_atomic(OUT, snap)
                await asyncio.sleep(max(0.2, POLL_SEC - (time.time() - t0)))
        except Exception as e:  # noqa: BLE001
            stale = dict(last_good) if last_good else {}
            stale.update(ok=False, ts=time.time(),
                         error=f"{type(e).__name__}: {e}")
            write_atomic(OUT, stale)
            await asyncio.sleep(backoff)
            backoff = min(30, backoff * 2)
        finally:
            if client is not None:
                try:
                    await client.disconnect()
                except Exception:
                    pass


if __name__ == "__main__":
    asyncio.run(run())
