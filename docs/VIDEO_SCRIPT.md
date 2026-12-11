# Video (prepared, not published)

A video of 2 minutes 40 seconds is generated from the running application by `tools/video/make_video.py`:

- voice-over: English text-to-speech (ffmpeg `flite`), the same text burned in as subtitles and kept as `.srt`;
- picture: Playwright recordings of the real dashboard and of terminal output. Terminal shots show the real output of commands run at recording time (`tools/humidity_collect.py`, `tools/sco.py`) or, for the long `./run_all.sh --reset`, the real output of the run that built the recorded instance. They are rendered in a page because a headless browser has no terminal window. The only thing added to the dashboard is an outline around the card being discussed;
- the humidity sentence and the number of comparisons are taken from the instance and the run log at recording time;
- the script refuses to produce a video longer than 4 minutes.

```bash
./run_all.sh --reset | tee /tmp/run.txt
tools/video/make_video.py --run-log /tmp/run.txt      # writes video_out/holiday-promise-check.mp4 and .srt
```

The generated file is in `docs/video/`. Nothing has been uploaded. The voice is synthetic; a human voice-over can replace it using the table below, which was the first draft of the script and still matches the order of the shots.

---

## First draft of the script (for a human recording)

Target length: about 3 minutes. Screen recording with voice-over. Everything shown is the running application; the numbers below are those of the data snapshot 2026-12-11 and are checked by `./run_all.sh`.

Before recording: `./run_all.sh --reset` has finished with `EVERYTHING PASSED`; `tools/dashboard_server.py` is running; browser at 1440 px wide on `http://localhost:8090/`. Do not show the password or the terminal line that sets it.

| Time | On screen | Voice-over |
|---|---|---|
| 0:00–0:15 | Dashboard, whole screen | "Sam runs the CrunchCo warehouse in the holiday rush. Holiday Promise Check puts on one screen what Sam needs to decide today, on top of InterSystems Supply Chain Orchestrator." |
| 0:15–0:40 | Terminal: `./run_all.sh --reset`, scroll to `EVERYTHING PASSED` | "One script starts the official SCO containers, downloads and loads the contest dataset, sets up the application and then checks it: more than a hundred comparisons against independent calculations." |
| 0:40–1:10 | Supplier card; hover a few bar segments | "Supplier performance comes from SCO Business KPIs on the built-in supply shipment cube. We show two references side by side. Against the committed time every supplier looks the same, around 60 percent. Against the requested time two suppliers stand out: Golden Oven Bakery and Prairie Crunch Snacks. Those are the calls to make." |
| 1:10–1:35 | Expiry card, then the lot lookup; pick PART003, then PART004 | "Eight lots are expired and 54 expire within three weeks. The lot API returns the next lot to use for an item and skips both groups. For butter sugar cookies five lots are too close to expiry and the API moves on to the first good one." |
| 1:35–2:10 | Humidity card and chart; then terminal: `tools/humidity_collect.py`; then the production message trace in the Management Portal (optional) | "Humidity readings come from an external weather service. A collector drops a file, an interoperability production picks it up, stores the readings and applies the rule: 85 percent for twelve hours in a row. We calibrated that on a month of history: four alerts instead of twenty-seven with a simple threshold. This is outdoor humidity used as a proxy; with a real sensor only the collector changes. Right now it is four hours, so the state is normal and no issue is open." |
| 2:10–2:25 | Terminal: `tools/sco.py PUT /api/holiday/humidity/config '{"locationId":"LOC-WARE-001","threshold":80,"minHours":6}'`, reload dashboard: state High, issue id; then delete the override | "The rule is configuration. Lower it and SCO gets an issue for the warehouse; put it back and the issue is closed." |
| 2:25–2:50 | Promise check card; select two orders | "Finally the question behind the name: which open orders can we really ship? Stock is shared, so orders are served by committed ship date and a lot only counts if it is still fresh on that date. One hundred of four hundred open orders are covered by today's stock. Candy canes are the bottleneck: seventy on hand, demand over five hundred." |
| 2:50–3:00 | Bottom of a card: the source line; then `docs/DASHBOARD_RECONCILIATION.md` | "Every card names its source, and every number on this screen is reconciled by a script in the repository." |

Notes for the recording:

- The humidity state depends on the weather at recording time; adapt the sentence at 1:35–2:10 to what the card shows.
- If the Management Portal is shown, use Interoperability → Production Configuration (namespace SC) and the message viewer for "Humidity File Service".
- Restore the humidity rule after the demonstration at 2:10: `DELETE FROM HolidayPromise_Data.HumidityConfig WHERE locationId='LOC-WARE-001'`, then `tools/humidity_collect.py --via rest`.
