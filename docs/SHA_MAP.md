# Commit id map

On 2026-12-11 the history of this repository was rewritten once, before it was made public. The only change:
the line `Claude-Session: <url>` was removed from every commit message, and references to earlier commit ids
inside two commit messages were replaced by the new ids. Authors, committers, dates, `Co-Authored-By` lines and
the content of every commit are unchanged: for each pair below the two commits have the same tree.

Log files in `logs/` are kept exactly as they were written, so they still show the ids from before the rewrite.
Use this table to translate them.

| Id in the logs (before) | Id now | Full id now | Subject |
|---|---|---|---|
| `2520d93` | `936308e` | `936308ed1f35c98b59ad0007bbab277de2c756a1` | Add SCO Community Edition 2026.1-1.7.3 probe |
| `37ed824` | `775874b` | `775874b5a3e4082bab158636f814430dc6e48a86` | Add introspection findings and REST/MDX helper |
| `998f240` | `3d0a9d5` | `3d0a9d5106b43cec489c19875d6f4413e9668119` | Add next-expiring lot REST API (task 2) with boundary tests |
| `7426d1b` | `40cadd3` | `40cadd3daec3d7d180d0b555adb42fe9ca6f7569` | Add supplier delivery KPIs (task 1) with SQL reconciliation and issue generation |
| `8b14d24` | `85f594b` | `85f594bf7fe8ac3b39f85fd314097a0e95dc79b3` | Add humidity ingestion from Open-Meteo with issue life cycle (task 3) |
| `1db8ce3` | `d623573` | `d623573f7dabf0695e34f64c6c17dd5b20e5dd3b` | Add run_all.sh and document the three implemented tasks |
| `0b16df7` | `dcaba4a` | `dcaba4a4a0f54413d45af2795123cefb40c16ba0` | Add check of the organiser announcement text |
| `5f99707` | `5b5d7b8` | `5b5d7b87d78c34fd88e7d286a013a5eb3e72d27d` | T3: humidity file inbound through the production (file service + ingest process), end-to-e |
| `8026a01` | `e80b895` | `e80b895a1d993db3b32800bf3e96146cb6a24b0e` | T3: sustained-high-humidity rule (85% for 12h), calibrated on 30 days of hourly history, c |
| `1c8e4f2` | `b39fecb` | `b39fecba67a6c926740ab63f673966023148d545` | T3: humidity cubes + SCO Business KPIs on them, reconciled with SQL; fix production setup  |
| `43ad7c2` | `15dafa0` | `15dafa05f542ab702a6c90c4ae038536b8102348` | T4: one-screen dashboard with a source label on every card, reconciliation of all 39 figur |
| `defd24a` | `9782ff6` | `9782ff61351c5e607f8e98af3f970727c64f097b` | Promise Check: open orders against shared stock on hand by committed ship date; reconciled |
| `e0c8cd9` | `91e9fa1` | `91e9fa1552cff0cbd565397dd49b175d00f1f977` | Prepare (not publish): English README with TL;DR and Bonus Table, video script; non-root f |
| `7aebeb5` | `3f8d0ef` | `3f8d0efeac607f780e9f392387a39f5ffabc9e30` | Clean-clone rebuild log; refreshed reconciliation outputs |
| `14b6d14` | `d15ccaa` | `d15ccaa3a2d128b693da23117a70b5d524a448aa` | Dashboard server: queue and retry the page's read-only calls; keep the log of the one fail |
| `2820207` | `4eaf15a` | `4eaf15a03a42ca0b5bc8e4f951cde1fc1850d9e0` | Gates 2-4: weather fixture fallback, reconcile retries, SKIPPED wording, Promise boundary/ |
| `f170496` | `08e8d14` | `08e8d14f70371081e855e6cc798c8bdc058a21b2` | Gate 1: fresh clone as non-root UID 1234 without sudo, README only (161 PASS); SKIPPED pat |
| `cc78d99` | `d789aad` | `d789aad5aebee5d9f2d4bd79f0b17765e5b668ac` | Gate 2 evidence: three consecutive clean runs as UID 1234 at 08e8d14 (161 PASS each), weat |
| `ef6bc00` | `1c9e930` | `1c9e9302ed14d9df8ca5ac97bff99aebf6c0f02c` | Embedded Python: humidity threshold profile (HolidayPromise.HumidityProfile), REST route,  |
| `06b1dd9` | `1e70e5e` | `1e70e5e3df6e8b9241f4302b7f5230cd4ae593d1` | Video tooling (Playwright + flite voice-over + subtitles), bug report and article drafts ( |
| `50e4016` | `ea92ead` | `ea92eada8e31acacecec854a4589e1049f745c55` | Video: profile shot, slower voice, docs; Bonus Table points to drafts and prepared video |
| `855ae16` | `c464c5b` | `c464c5bb748864be2c4bae185184c6dabeca55b7` | Final evidence for ea92ead: three consecutive clean runs as UID 1234 (176 PASS each), rege |
| `4aaeb81` | `557c028` | `557c0280aa504b5893da8f7d96e1c79c495f6192` | Add MIT LICENSE; publication checklist and Open Exchange listing draft (nothing published) |
| `74a9772` | `ed3d8c6` | `ed3d8c6c9ac9949be23c7f05b9df2f5744eb2501` | LICENSE holder JY Yu; bug reports reproduced on a clean instance (script and log); video q |

Ids that the documentation refers to:

- gate runs (`logs/gate1/`, `logs/gate2/`): `f170496` in the logs is `08e8d14` now;
- final code commit (`logs/final/`): `50e4016` in the logs is `ea92ead` now.

How it was checked: a bundle of the old history was taken and restored in a drill first; then, for all 24 commits,
tree id, author, committer and both dates were compared old against new, the message difference was required to be
exactly the removed line (plus the two id replacements), and every file version and message in the new history
was scanned for the session link, keys and tokens.

Commits made after the rewrite are not in this table.
