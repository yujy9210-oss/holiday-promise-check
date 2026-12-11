#!/usr/bin/env python3
"""Builds the demo video from the running application: English voice-over (ffmpeg flite), Playwright
recordings of the dashboard and of terminal output, burned-in subtitles. Nothing is uploaded anywhere.

  export SCO_PASSWORD=...            # as for run_all.sh
  ./run_all.sh --reset               # the application must be up; keep its output for the terminal shot:
  tools/video/make_video.py --run-log <file with the output of run_all.sh> [--out video_out]

Needs: ffmpeg built with libflite, libass and libx264; node with playwright. Result: <out>/holiday-promise-check.mp4
and <out>/holiday-promise-check.srt. The video must stay under 4 minutes; the script fails if it does not."""
import argparse, json, os, re, subprocess, sys, time, urllib.request
ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.join(ROOT, "tools"))
import sco
MAX_SECONDS = 240
PAD = 1.0                                    # silence after each segment
HOLD = {"config": 6.0, "profile": 2.0}       # extra seconds on screen where there is something to read
TEMPO = 0.9                                  # the flite voice is fast; slow it down a little

ap = argparse.ArgumentParser()
ap.add_argument("--run-log", required=True); ap.add_argument("--out", default=os.path.join(ROOT, "video_out"))
ap.add_argument("--url", default="http://localhost:8090/"); ap.add_argument("--voice", default="slt")
a = ap.parse_args()
os.makedirs(a.out, exist_ok=True)
work = os.path.join(a.out, "work"); os.makedirs(work, exist_ok=True)
def sh(*cmd):
    r = subprocess.run(cmd, capture_output=True, text=True)
    if r.returncode: sys.exit(f"FAILED: {' '.join(cmd)[:300]}\n{r.stderr[-1500:]}")
    return r.stdout

# ---- the dashboard must answer; start the local proxy if it is not running
server = None
def up():
    try: return urllib.request.urlopen(a.url, timeout=5).status == 200
    except Exception: return False
if not up():
    server = subprocess.Popen([sys.executable, os.path.join(ROOT, "tools", "dashboard_server.py")], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    for _ in range(20):
        time.sleep(0.5)
        if up(): break
    else: sys.exit("dashboard server did not start")

# ---- facts that depend on the moment of recording
status = json.loads(sco.call("GET", "/api/holiday/humidity/status")[2])[0]
log = open(a.run_log).read()
n_pass = len(re.findall(r"^PASS", log, re.M))
if "EVERYTHING PASSED" not in log or re.search(r"^FAIL", log, re.M): sys.exit("the run log does not end with EVERYTHING PASSED")
fixture = status["source"] == "generated-fixture"
now = (f"Right now the reading is {round(status['currentHumidity'])} percent, {status['currentRunHours']} hours in a row above the limit, "
       + ("so an issue is open for the warehouse." if status["state"] == "High" else "so the state is normal and no issue is open."))
if fixture: now = "The weather service could not be reached for this recording, so the readings on screen are a generated series, and the card says so. " + now

# ---- segments: text is the subtitle, say (optional) is what the voice reads when the spelling differs
SEG = [
 ("intro", "Sam runs the CrunchCo warehouse in the holiday rush. Holiday Promise Check puts on one screen what Sam needs to decide today. It is built on InterSystems Supply Chain Orchestrator."),
 ("run", f"One script starts the official containers, loads the contest dataset, sets up the application and then checks it: {n_pass} comparisons against independent calculations in this run."),
 ("suppliers", "Supplier performance comes from Business KPIs on the built-in shipment cube. We show two references side by side. Against the committed time every supplier looks the same, around 60 percent. Against the requested time two suppliers stand out: Golden Oven Bakery and Prairie Crunch Snacks."),
 ("lots", "Eight lots are expired and 54 expire within three weeks. The lot API returns the next lot to use and skips both groups. For butter sugar cookies, five lots are too close to expiry, and the API moves on to the first good one."),
 ("humidity", "Humidity readings come from an external weather service. A collector drops a file, and an interoperability production picks it up, stores the readings and applies the rule: 85 percent for twelve hours in a row. This is outdoor humidity, used as a stand-in for a warehouse sensor. " + now),
 ("config", "The rule is configuration. Lower it for this location, and Supply Chain Orchestrator gets an issue for the warehouse. Remove the change, and the issue is closed."),
 ("promise", "Finally, the question behind the name: which open orders can we really ship? Stock is shared, so orders are served by committed ship date, and a lot only counts if it is still fresh on that date. One hundred of four hundred open orders are covered by today's stock. Candy canes are the bottleneck: seventy on hand, demand over five hundred. This is the result of that priority, not the largest possible number."),
 ("profile", "To choose the rule, a threshold profile runs in Embedded Python inside the database: for each candidate threshold, the hours above it, the longest run, and how many alerts it would have raised."),
 ("closing", "Every card names its source, and every number on this screen is reconciled by a script in the repository."),
]
SAY = {"KPIs": "K P I's", "API": "A P I", "CrunchCo": "Crunch Co"}

plan, t = [], 0.0
for sid, text in SEG:
    say = text
    for k, v in SAY.items(): say = say.replace(k, v)
    txt = os.path.join(work, sid + ".txt"); open(txt, "w").write(say)
    wav = os.path.join(work, sid + ".wav")
    sh("ffmpeg", "-y", "-loglevel", "error", "-f", "lavfi", "-i", f"flite=textfile={txt}:voice={a.voice},atempo={TEMPO}", "-ar", "44100", wav)
    d = float(sh("ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", wav))
    dur = round(d + PAD + HOLD.get(sid, 0), 2)
    plan.append({"id": sid, "text": text, "audio": d, "duration": dur, "start": round(t, 2)}); t = round(t + dur, 2)
print(f"voice-over: {len(plan)} segments, {t:.1f} s in total")
if t > MAX_SECONDS: sys.exit(f"the video would be {t:.1f} s, more than {MAX_SECONDS} s")

# ---- record
json.dump({"url": a.url, "runLog": os.path.abspath(a.run_log), "segments": plan}, open(os.path.join(work, "plan.json"), "w"), indent=1)
r = subprocess.run(["node", os.path.join(ROOT, "tools", "video", "record.js"), os.path.join(work, "plan.json"), work])
if r.returncode: sys.exit("recording failed")
shots = json.load(open(os.path.join(work, "shots.json")))

# ---- one mp4 per segment: its shots one after the other, with the voice
parts = []
for s in plan:
    clips = []
    for i, c in enumerate([c for c in shots if c["segment"] == s["id"]]):
        clip = os.path.join(work, f"{s['id']}_{i}.mp4")
        sh("ffmpeg", "-y", "-loglevel", "error", "-ss", str(c["offset"]), "-i", os.path.join(work, c["file"]), "-t", str(c["length"]),
           "-r", "25", "-an", "-c:v", "libx264", "-preset", "medium", "-crf", "20", "-pix_fmt", "yuv420p", clip)
        clips.append(clip)
    lst = os.path.join(work, s["id"] + ".list"); open(lst, "w").write("".join(f"file '{c}'\n" for c in clips))
    part = os.path.join(work, s["id"] + ".mp4")
    sh("ffmpeg", "-y", "-loglevel", "error", "-f", "concat", "-safe", "0", "-i", lst, "-i", os.path.join(work, s["id"] + ".wav"),
       "-filter_complex", f"[0:v]tpad=stop_mode=clone:stop_duration=2[v];[1:a]apad[a]", "-map", "[v]", "-map", "[a]", "-t", str(s["duration"]),
       "-r", "25", "-c:v", "libx264", "-preset", "medium", "-crf", "20", "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "128k", part)
    parts.append(part)

# ---- subtitles: the sentences of each segment, time shared by length
def stamp(x): return "%02d:%02d:%02d,%03d" % (x // 3600, x % 3600 // 60, x % 60, round(x % 1 * 1000) % 1000)
srt, n = [], 0
for s in plan:
    sent = [x.strip() for x in re.split(r"(?<=[.?!:])\s+", s["text"]) if x.strip()]
    total, at = sum(len(x) for x in sent), s["start"]
    for x in sent:
        d = s["audio"] * len(x) / total; n += 1
        srt.append(f"{n}\n{stamp(at)} --> {stamp(at + d - 0.05)}\n{x}\n"); at += d
srt_path = os.path.join(a.out, "holiday-promise-check.srt"); open(srt_path, "w").write("\n".join(srt))

lst = os.path.join(work, "all.list"); open(lst, "w").write("".join(f"file '{p}'\n" for p in parts))
out = os.path.join(a.out, "holiday-promise-check.mp4")
esc = srt_path.replace("\\", "/").replace(":", "\\:").replace("'", "\\'")
sh("ffmpeg", "-y", "-loglevel", "error", "-f", "concat", "-safe", "0", "-i", lst,
   "-vf", f"subtitles='{esc}':force_style='FontName=DejaVu Sans,FontSize=13,Outline=1,Shadow=0,MarginV=18'",
   "-c:v", "libx264", "-preset", "medium", "-crf", "23", "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "128k", "-movflags", "+faststart", out)
dur = float(sh("ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", out))
if server: server.terminate()
print(f"{out}: {dur:.1f} s, {os.path.getsize(out) / 1e6:.1f} MB; humidity source at recording time: {status['source']}, state {status['state']}")
if dur > MAX_SECONDS: sys.exit(f"the video is {dur:.1f} s, more than {MAX_SECONDS} s")
