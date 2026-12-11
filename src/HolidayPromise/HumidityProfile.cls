/// Embedded Python: a profile of the stored hourly humidity readings of one location.
/// It answers "which threshold and duration make a useful alert here?" from the readings that are already
/// in IRIS: percentiles of the hourly values and, for each candidate threshold, the hours at or above it,
/// the longest unbroken run and the number of episodes that would have raised the sustained-humidity rule.
/// Same run definition as HolidayPromise.Humidity: consecutive hours at or above the threshold, a missing hour ends a run.
/// Only observed hours (kind = hourly) are used; forecast hours are not part of the profile.
Class HolidayPromise.HumidityProfile
{

/// locationId: SC_Data.Location uid; thresholds: comma-separated percentages; minHours: run length that counts as an episode.
/// Returns the profile as a JSON string.
ClassMethod Profile(locationId As %String, thresholds As %String = "75,80,85,90", minHours As %Integer = 12) As %String [ Language = python ]
{
    import iris, json, statistics
    from datetime import datetime, timedelta

    rs = iris.sql.exec(
        "SELECT observedAt, relativeHumidity FROM HolidayPromise_Data.HumidityReading "
        "WHERE locationId = ? AND kind = 'hourly' ORDER BY observedAt", locationId)
    series = [(datetime.strptime(str(row[0])[:19], "%Y-%m-%d %H:%M:%S"), float(row[1])) for row in rs]
    out = {"locationId": locationId, "minHours": int(minHours), "engine": "embedded-python",
           "hours": len(series), "thresholds": []}
    if not series:
        return json.dumps(out)
    values = [v for _, v in series]
    out["from"] = series[0][0].strftime("%Y-%m-%d %H:%M:%S")
    out["to"] = series[-1][0].strftime("%Y-%m-%d %H:%M:%S")
    out["min"], out["max"] = min(values), max(values)
    out["mean"] = round(statistics.fmean(values), 2)
    if len(values) > 1:
        q = statistics.quantiles(values, n=100, method="inclusive")
        out["percentiles"] = {"p50": round(q[49], 2), "p75": round(q[74], 2), "p90": round(q[89], 2), "p95": round(q[94], 2)}
    one_hour = timedelta(hours=1)
    for t in [float(x) for x in str(thresholds).split(",") if x.strip() != ""]:
        runs, run, prev = [], 0, None
        for ts, v in series:
            if prev is not None and ts - prev != one_hour and run:
                runs.append(run)
                run = 0
            if v >= t:
                run += 1
            elif run:
                runs.append(run)
                run = 0
            prev = ts
        if run:
            runs.append(run)
        out["thresholds"].append({
            "threshold": t,
            "hoursAtOrAbove": sum(1 for v in values if v >= t),
            "longestRunHours": max(runs) if runs else 0,
            "episodes": sum(1 for r in runs if r >= int(minHours)),
        })
    return json.dumps(out)
}

}
