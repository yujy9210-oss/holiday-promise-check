// Records the shots of the demo video with headless Chromium (Playwright).
//   node tools/video/record.js PLAN.json OUTDIR
// PLAN.json: {"url": dashboard url, "runLog": file with real run_all.sh output, "segments": [{"id", "duration"}]}
// For every shot it writes OUTDIR/<segment>_<n>.webm and, in OUTDIR/shots.json, the offset at which the shot
// starts inside the recording (after the page has loaded) and its length.
// What is recorded is the running application. Terminal shots show the real output of commands that this
// script runs at recording time (or, for the long run_all.sh, the real output kept in a log file); they are
// rendered in a page because a headless browser has no terminal window. The only thing added to the
// dashboard is an outline around the card that the voice-over is talking about.
const { chromium } = require('playwright');
const { execFileSync } = require('child_process');
const fs = require('fs'), path = require('path');
const plan = JSON.parse(fs.readFileSync(process.argv[2], 'utf8')), outDir = process.argv[3];
const ROOT = path.resolve(__dirname, '..', '..'), URL_ = plan.url || 'http://localhost:8090/';
const W = 1440, H = 900, sleep = ms => new Promise(r => setTimeout(r, ms));
const run = (cmd, args) => { try { return execFileSync(cmd, args, { cwd: ROOT, encoding: 'utf8', stdio: ['ignore', 'pipe', 'pipe'] }); } catch (e) { return (e.stdout || '') + (e.stderr || ''); } };
const sco = (...a) => run('python3', ['tools/sco.py', ...a]);
const LOC = 'LOC-WARE-001';

// ---- dashboard helpers
async function dash(page) { await page.goto(URL_); await page.waitForSelector('body[data-ready="1"]', { timeout: 120000 }); await sleep(600); }
async function focus(page, ids, top) {
  await page.evaluate(([ids, top]) => {
    document.querySelectorAll('.card').forEach(c => { c.style.outline = ''; });
    ids.forEach(id => { const c = document.getElementById(id); c.style.outline = '3px solid #e8a33d'; c.style.outlineOffset = '2px'; });
    if (top !== null) window.scrollTo({ top: top === undefined ? Math.max(0, document.getElementById(ids[0]).getBoundingClientRect().top + window.scrollY - 90) : top, behavior: 'smooth' });
  }, [ids, top]);
}
// ---- terminal helpers
const TERM = title => `<html><body style="margin:0;background:#11151c;color:#d7dde8;font:17px/1.5 'DejaVu Sans Mono',monospace">
<div style="background:#262c38;color:#9aa5b8;padding:8px 16px;font-size:14px">${title}</div>
<pre id="t" style="margin:0;padding:14px 18px;height:${H - 70}px;overflow:hidden;white-space:pre-wrap"></pre></body></html>`;
async function term(page, title) { await page.setContent(TERM(title)); }
async function type(page, cmd, ms) {
  await page.evaluate(() => { document.getElementById('t').append('$ '); });
  const step = Math.max(8, ms / cmd.length);
  for (const ch of cmd) { await page.evaluate(c => { document.getElementById('t').append(c); }, ch); await sleep(step); }
  await page.evaluate(() => { document.getElementById('t').append('\n'); });
}
async function print(page, text, ms) {
  const lines = text.replace(/\s+$/, '').split('\n'), step = ms / Math.max(1, lines.length);
  for (const l of lines) { await page.evaluate(s => { const t = document.getElementById('t'); t.append(s + '\n'); t.scrollTop = t.scrollHeight; }, l); await sleep(step); }
}

// ---- the shots: prep runs before the shot starts (not shown), act gets the shot length in ms
const SHOTS = {
  intro: [{ share: 1, prep: dash, act: async () => {} }],
  run: [{ share: 1,
    prep: async (p, st) => { await term(p, 'terminal: real output of ./run_all.sh --reset (' + path.basename(plan.runLog) + ')'); st.log = fs.readFileSync(plan.runLog, 'utf8'); },
    act: async (p, ms, st) => { await type(p, './run_all.sh --reset', ms * 0.1); await print(p, st.log, ms * 0.72); } }],
  suppliers: [{ share: 1, prep: dash, act: async (p, ms) => { await focus(p, ['card-otd'], 0); await sleep(ms * 0.3); await focus(p, ['card-sup']); } }],
  lots: [{ share: 1, prep: dash, act: async (p, ms) => {
    await focus(p, ['card-exp']); await sleep(ms * 0.3); await focus(p, ['card-lot'], null);
    await p.selectOption('#item', 'PART003'); } }],
  humidity: [
    { share: 0.35, prep: async (p, st) => { await term(p, 'terminal: tools/humidity_collect.py (run now)'); st.out = run('python3', ['tools/humidity_collect.py']); },
      act: async (p, ms, st) => { await type(p, 'tools/humidity_collect.py', ms * 0.2); await print(p, st.out, ms * 0.3); } },
    { share: 0.65, prep: dash, act: async (p, ms) => { await focus(p, ['card-hum'], 0); await sleep(ms * 0.4); await focus(p, ['card-series']); } }],
  config: [
    { share: 0.4,
      prep: async (p, st) => {       // lower the rule for the location until the state is High; real calls, real answers
        await term(p, 'terminal: tools/sco.py (run now)');
        for (const [t, h] of [[80, 6], [70, 3], [50, 1], [1, 1]]) {
          st.body = JSON.stringify({ locationId: LOC, threshold: t, minHours: h });
          st.put = sco('PUT', '/api/holiday/humidity/config', st.body);
          st.status = sco('GET', '/api/holiday/humidity/status');
          if (/"state":"High"/.test(st.status)) break;
        }
      },
      act: async (p, ms, st) => {
        await type(p, `tools/sco.py PUT /api/holiday/humidity/config '${st.body}'`, ms * 0.3); await print(p, st.put.slice(0, 900), ms * 0.15);
        await type(p, 'tools/sco.py GET /api/holiday/humidity/status', ms * 0.15); await print(p, st.status.slice(0, 900), ms * 0.1); } },
    { share: 0.35, prep: dash, act: async p => { await focus(p, ['card-hum'], 0); } },
    { share: 0.25,
      prep: async (p, st) => {       // remove the override and evaluate again
        sco('SQL', `DELETE FROM HolidayPromise_Data.HumidityConfig WHERE locationId='${LOC}'`);
        sco('POST', '/api/holiday/humidity/readings', JSON.stringify({ locationId: LOC, source: 'evaluation-only', readings: [] }));
        await dash(p); },
      act: async p => { await focus(p, ['card-hum'], 0); } }],
  promise: [{ share: 1, prep: dash, act: async (p, ms) => {
    await focus(p, ['card-promise']); await sleep(ms * 0.45);
    const v = await p.$$eval('#prorder option', o => o.map(x => x.value));
    await p.selectOption('#prorder', v[Math.min(40, v.length - 1)]); await sleep(ms * 0.25); await p.selectOption('#prorder', v[Math.min(120, v.length - 1)]); } }],
  profile: [{ share: 1,
    prep: async (p, st) => { await term(p, 'terminal: tools/sco.py (run now)'); st.q = `/api/holiday/humidity/profile?locationId=${LOC}&thresholds=75,80,85,90&minHours=12`;
      const out = sco('GET', st.q), i = out.indexOf('{');
      try { st.out = out.slice(0, i) + JSON.stringify(JSON.parse(out.slice(i)), null, 1).replace(/\{\n\s+"threshold"/g, '{ "threshold"').replace(/,\n\s+"(hoursAtOrAbove|longestRunHours|episodes)"/g, ', "$1"').replace(/\n\s+\}/g, ' }'); } catch (e) { st.out = out; } },
    act: async (p, ms, st) => { await type(p, `tools/sco.py GET '${st.q}'`, ms * 0.2); await print(p, st.out, ms * 0.25); } }],
  closing: [
    { share: 0.5, prep: dash, act: async (p, ms) => { await focus(p, ['card-sup', 'card-exp']); await sleep(ms * 0.5); await focus(p, ['card-promise', 'card-series']); } },
    { share: 0.5, prep: async (p, st) => { await term(p, 'docs/DASHBOARD_RECONCILIATION.md'); st.doc = fs.readFileSync(path.join(ROOT, 'docs/DASHBOARD_RECONCILIATION.md'), 'utf8').split('\n').slice(0, 60).map(l => l.slice(0, 150)).join('\n'); },
      act: async (p, ms, st) => { await print(p, st.doc, ms * 0.7); } }],
};

(async () => {
  fs.mkdirSync(outDir, { recursive: true });
  const browser = await chromium.launch(), shots = [];
  for (const seg of plan.segments) {
    const list = SHOTS[seg.id]; if (!list) throw new Error('no shots for segment ' + seg.id);
    for (let n = 0; n < list.length; n++) {
      const s = list[n], ms = Math.round(seg.duration * 1000 * s.share), state = {};
      const ctx = await browser.newContext({ viewport: { width: W, height: H }, recordVideo: { dir: outDir, size: { width: W, height: H } } });
      const page = await ctx.newPage(), t0 = Date.now();
      await s.prep(page, state);
      const offset = (Date.now() - t0) / 1000 + 0.25, tAct = Date.now();
      await s.act(page, ms, state);
      await sleep(Math.max(0, ms - (Date.now() - tAct)) + 700);
      const video = page.video(); await ctx.close();
      const file = `${seg.id}_${n}.webm`; fs.renameSync(await video.path(), path.join(outDir, file));
      shots.push({ segment: seg.id, file, offset: Number(offset.toFixed(2)), length: ms / 1000 });
      console.log(`shot ${file}: offset ${offset.toFixed(2)} s, length ${(ms / 1000).toFixed(2)} s`);
    }
  }
  await browser.close();
  fs.writeFileSync(path.join(outDir, 'shots.json'), JSON.stringify(shots, null, 1));
})().catch(e => { console.error(e); process.exit(1); });
