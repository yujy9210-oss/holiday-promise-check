#!/usr/bin/env python3
"""Humidity collector (contest task 3): Open-Meteo -> SCO.

Reads the warehouse coordinates from SCO (SC_Data.Location via the Data API), asks Open-Meteo for the
current and hourly forecast relative humidity at that point, and hands the readings to SCO.

Delivery (--via):
  file  (default) write a JSON file into the drop directory watched by the production's
        "Humidity File Service" (EnsLib.File.InboundAdapter) -> "Humidity Ingest Process".
  rest  POST /api/holiday/humidity/readings (synchronous; prints the evaluation).
Either way the readings are stored and the humidity issue is opened / refreshed / closed.
Open-Meteo needs no API key. SCO password comes from $SCO_PASSWORD.

usage: humidity_collect.py [LOCATION_UID] [--via file|rest] [--threshold N] [--drop-dir DIR]
       (default location: LOC-WARE-001)
"""
import json, os, sys, time, urllib.parse, urllib.request
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import sco

SOURCE = "open-meteo"
WEATHER_URL = "https://api.open-meteo.com/v1/forecast"

def fetch_weather(lat, lon, attempts=6):
    q = urllib.parse.urlencode({"latitude": lat, "longitude": lon, "current": "relative_humidity_2m,temperature_2m",
                                "hourly": "relative_humidity_2m,temperature_2m", "forecast_days": 3, "timezone": "UTC"})
    last = None
    for i in range(attempts):          # the session proxy occasionally resets the connection: retry with backoff
        try:
            with urllib.request.urlopen(f"{WEATHER_URL}?{q}", timeout=30) as r:
                return json.loads(r.read().decode())
        except Exception as e:
            last = e
            time.sleep(2 * (i + 1))
    raise SystemExit(f"weather source unreachable after {attempts} attempts: {last}")

def main():
    args = [a for a in sys.argv[1:]]
    threshold = None
    if "--threshold" in args:
        i = args.index("--threshold"); threshold = float(args[i + 1]); del args[i:i + 2]
    via = "file"
    if "--via" in args:
        i = args.index("--via"); via = args[i + 1]; del args[i:i + 2]
    drop_dir = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "sco-community-setup-example", "external", "humidity", "in")
    if "--drop-dir" in args:
        i = args.index("--drop-dir"); drop_dir = args[i + 1]; del args[i:i + 2]
    location = args[0] if args else "LOC-WARE-001"

    st, _, txt = sco.call("GET", f"/api/SC/scdata/v1/locations/{urllib.parse.quote(location)}")
    if st != 200:
        raise SystemExit(f"location {location}: HTTP {st} {txt[:200]}")
    loc = json.loads(txt)
    try:
        lat, lon = (float(x) for x in loc["coordinates"].split(","))
    except Exception:
        raise SystemExit(f"location {location} has no usable coordinates: {loc.get('coordinates')!r}")
    print(f"location {loc['uid']} ({loc.get('name')}, {loc.get('city')} {loc.get('stateProvince')}) at {lat}, {lon}")

    w = fetch_weather(lat, lon)
    cur = w["current"]
    readings = [{"observedAt": cur["time"], "kind": "current", "relativeHumidity": cur["relative_humidity_2m"], "temperatureC": cur.get("temperature_2m")}]
    h = w["hourly"]
    for t, rh, temp in zip(h["time"], h["relative_humidity_2m"], h["temperature_2m"]):
        if t > cur["time"] and rh is not None:
            readings.append({"observedAt": t, "kind": "forecast", "relativeHumidity": rh, "temperatureC": temp})
    print(f"{SOURCE}: current {cur['relative_humidity_2m']}% at {cur['time']}Z, {len(readings) - 1} hourly forecast readings")

    body = {"locationId": loc["uid"], "source": SOURCE, "readings": readings}
    if threshold is not None: body["threshold"] = threshold
    if via == "file":
        name = f"humidity_{loc['uid']}_{cur['time'].replace(':', '').replace('-', '')}_{int(time.time())}.json"
        tmp = os.path.join(drop_dir, name + ".part")          # the service only picks up *.json
        with open(tmp, "w") as f:
            json.dump(body, f)
        os.chmod(tmp, 0o666)                                  # the IRIS user must be able to move it
        os.rename(tmp, os.path.join(drop_dir, name))
        print(f"dropped {name} into {os.path.normpath(drop_dir)} for the Humidity File Service")
        return
    st, _, txt = sco.call("POST", "/api/holiday/humidity/readings", body)
    print(f"POST /api/holiday/humidity/readings -> HTTP {st}")
    print(txt)
    sys.exit(0 if st == 200 else 1)

if __name__ == "__main__":
    main()
