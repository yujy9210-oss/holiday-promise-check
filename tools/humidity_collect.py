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

If Open-Meteo cannot be reached after 6 attempts (or with --fixture), a generated fixture is loaded instead and
labelled with the source name 'generated-fixture'; the output says so.

usage: humidity_collect.py [LOCATION_UID] [--via file|rest] [--past-days N] [--drop-dir DIR] [--fixture]
                           [--threshold N] [--min-hours N]   (one-off rule overrides, not saved)
       (default location: LOC-WARE-001)
"""
import json, os, sys, time, urllib.parse, urllib.request
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import sco

SOURCE = "open-meteo"
WEATHER_URL = os.environ.get("WEATHER_URL", "https://api.open-meteo.com/v1/forecast")
FIXTURE_SOURCE = "generated-fixture"

def fetch_weather(lat, lon, past_days=2, attempts=6):
    q = urllib.parse.urlencode({"latitude": lat, "longitude": lon, "current": "relative_humidity_2m,temperature_2m",
                                "hourly": "relative_humidity_2m,temperature_2m", "forecast_days": 3, "past_days": past_days, "timezone": "UTC"})
    last = None
    for i in range(attempts):          # the session proxy occasionally resets the connection: retry with backoff
        try:
            with urllib.request.urlopen(f"{WEATHER_URL}?{q}", timeout=30) as r:
                return json.loads(r.read().decode()), None
        except Exception as e:
            last = e
            time.sleep(2 * (i + 1))
    return None, last

def fixture(past_days):
    """Synthetic hourly humidity in the shape of the weather source's answer, for when it cannot be reached.
    Deterministic (no randomness): a daily cycle plus a slow multi-day swing, anchored on the current UTC hour.
    It is NOT weather data; readings loaded from it carry the source name 'generated-fixture'."""
    import datetime, math
    now = datetime.datetime.now(datetime.timezone.utc).replace(minute=0, second=0, microsecond=0, tzinfo=None)
    start = (now - datetime.timedelta(days=past_days)).replace(hour=0)
    times, rh, temp = [], [], []
    for i in range((past_days + 3) * 24):
        t = start + datetime.timedelta(hours=i); d = (t - datetime.datetime(2026, 1, 1)).total_seconds() / 3600
        v = 68 + 16 * math.cos(2 * math.pi * (t.hour - 5) / 24) + 14 * math.sin(2 * math.pi * d / (24 * 4.5)) + 5 * math.sin(2 * math.pi * d / 37)
        times.append(t.strftime("%Y-%m-%dT%H:%M")); rh.append(int(max(20, min(100, round(v))))); temp.append(round(2 + 4 * math.cos(2 * math.pi * (t.hour - 15) / 24), 1))
    i_now = times.index(now.strftime("%Y-%m-%dT%H:%M"))
    return {"current": {"time": times[i_now], "relative_humidity_2m": rh[i_now], "temperature_2m": temp[i_now]},
            "hourly": {"time": times, "relative_humidity_2m": rh, "temperature_2m": temp}}

def main():
    args = [a for a in sys.argv[1:]]
    threshold = None
    if "--threshold" in args:
        i = args.index("--threshold"); threshold = float(args[i + 1]); del args[i:i + 2]
    min_hours = None
    if "--min-hours" in args:
        i = args.index("--min-hours"); min_hours = int(args[i + 1]); del args[i:i + 2]
    past_days = 2
    if "--past-days" in args:
        i = args.index("--past-days"); past_days = int(args[i + 1]); del args[i:i + 2]
    use_fixture = "--fixture" in args
    if use_fixture: args.remove("--fixture")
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

    source = SOURCE
    w, err = (None, "--fixture given") if use_fixture else fetch_weather(lat, lon, past_days)
    if w is None:
        # The pipeline behind the collector must stay testable without the internet: use a generated fixture
        # and say so. Everything loaded from it is labelled with the source name 'generated-fixture'.
        print(f"WEATHER SOURCE NOT USED ({err}): loading a GENERATED FIXTURE, not real weather data")
        w, source = fixture(past_days), FIXTURE_SOURCE
    cur = w["current"]
    readings = [{"observedAt": cur["time"], "kind": "current", "relativeHumidity": cur["relative_humidity_2m"], "temperatureC": cur.get("temperature_2m")}]
    h = w["hourly"]
    n_hourly = n_forecast = 0
    for t, rh, temp in zip(h["time"], h["relative_humidity_2m"], h["temperature_2m"]):
        if rh is None: continue
        kind = "forecast" if t > cur["time"] else "hourly"     # past hours: the source's hourly values
        readings.append({"observedAt": t, "kind": kind, "relativeHumidity": rh, "temperatureC": temp})
        if kind == "forecast": n_forecast += 1
        else: n_hourly += 1
    print(f"{source}: current {cur['relative_humidity_2m']}% at {cur['time']}Z, {n_hourly} past hourly readings, {n_forecast} hourly forecast readings")

    body = {"locationId": loc["uid"], "source": source, "readings": readings}
    if threshold is not None: body["threshold"] = threshold
    if min_hours is not None: body["minHours"] = min_hours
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
