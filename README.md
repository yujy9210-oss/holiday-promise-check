# Holiday Promise Check

**TL;DR** — A warehouse desk for Sam at CrunchCo, built on InterSystems Supply Chain Orchestrator (SCO) Community Edition 2026.1-1.7.3. One script starts SCO, loads the contest dataset and sets everything up. It gives Sam supplier on-time KPIs (committed and requested, side by side), a REST API that picks the next lot to use (skipping expired lots and lots expiring within 21 days), a humidity alert fed by an external weather source through an interoperability production, a one-screen dashboard where every card names its data source, and a Promise Check that tells which open sales orders today's stock can actually cover. Every number on the screen is reconciled against an independent calculation by a script in this repository.

Built for the InterSystems Programming Contest "Holiday Rush Supply Chain".

![Dashboard](docs/screenshots/dashboard.png)

## Quick start

Requirements:

- Linux or macOS shell with `bash`, `git`, `curl` and `python3` 3.8 or later (standard library only).
- Docker with the Compose plugin, the daemon running, and your user allowed to use it (`docker ps` works without `sudo`). **No `sudo` is needed by the scripts**: the instance data directory must belong to the container's IRIS user, and the script sets that through a short-lived container. This was tested from a fresh clone as a non-root user with UID 1234, without `sudo` (log: `logs/gate1/run_all_uid1234.txt`).
- Network access to `containers.intersystems.com` and `github.com`. `api.open-meteo.com` is used for the weather readings; if it cannot be reached the collector loads a generated fixture instead and says so (see task 3).
- Free ports 52773 (SCO web gateway), 1972 and 8090 (dashboard).
- Optional: Node with Playwright, used only by the dashboard reconciliation check. Without it that one check is reported as "SKIPPED (not verified in this run)" and the final line reads `ALL EXECUTED CHECKS PASSED, NOT VERIFIED: dashboard-reconciliation`.

```bash
git clone https://github.com/yujy9210-oss/holiday-promise-check.git
cd holiday-promise-check

# superuser password of the SCO Community Edition instance; the default is documented in the official
# getting-started article linked below. It is read from the environment and never written to a file.
export SCO_PASSWORD='<superuser password>'

./run_all.sh --reset                 # start SCO, load the dataset, set up, run every check (about 4 minutes once the images are pulled)
python3 tools/dashboard_server.py    # then open http://localhost:8090/
```

`run_all.sh` ends with `EVERYTHING PASSED.` and exit code 0 when all checks ran and passed. If the weather source could not be reached, the same line adds that the humidity readings of this run are a generated fixture. `./run_all.sh` without `--reset` re-runs on the existing instance. `./probe.sh --down` stops the containers.

What the script does, in order:

1. `probe.sh`: clones the official setup repository [`intersystems-community/sco-community-setup-example`](https://github.com/intersystems-community/sco-community-setup-example) and the contest dataset [`isc-chlangle/sc-developer-contest-setup`](https://github.com/isc-chlangle/sc-developer-contest-setup) at pinned commits, starts the two official containers (`supplychainorchestrator-community:2026.1-1.7.3` and `webgateway:2026.1`), loads the 17 CSV files (30,938 rows) into `SC_Data` and verifies the row counts. The dataset is downloaded by the script; it is not stored in this repository.
2. `tools/deploy.sh`: compiles `src/`, creates the REST web application `/api/holiday`, adds the humidity file service and process to the SCO production, builds the humidity cubes.
3. `tools/kpi_deploy.sh`: creates the six SCO Business KPIs in `kpi/`.
4. Runs the checks in `checks/` (see "Checks" below).

Official getting-started article (image, ports, default credentials): <https://community.intersystems.com/post/getting-started-supply-chain-orchestrator-community-edition>

## What it does, task by task

### 1. Supplier performance KPI

SCO features: Analytics Cube (`SupplyShipmentCube`), Business KPI, Issue.

| Business KPI (`kpi/*.json`) | Meaning | Value at the snapshot date |
|---|---|---|
| `SupplierOnTimeDeliveryCommitted` | delivered supply shipments that arrived no more than 8 h after the committed time | 994 / 1,667 = 59.6% |
| `SupplierOnTimeDeliveryRequested` | the same against the requested time | 1,381 / 1,667 = 82.8% |
| `SupplierLateDeliveryCommitted` | complement of the first | 673 / 1,667 = 40.4% |
| `InboundShipmentExpectedLate` (`issueKpi`) | shipments in transit whose ETA is more than 8 h after the committed time | 23, one SCO issue each |

- The 8-hour bands (Early / OnTime / Late) are those of the built-in cube. Early counts as on time.
- Both references are shown because they rank the suppliers differently: against the committed time all six suppliers are between 56% and 67%; against the requested time four are above 89% and two (Golden Oven Bakery 63.7%, Prairie Crunch Snacks 59.6%) stand out.
- Every KPI expands by supplier, carrier and ship month: `GET /api/SC/scbi/v1/kpi/values/SupplierOnTimeDeliveryCommitted?expandDimension=supplier`.
- Check: `checks/t1_reconcile.py` (KPI values against SQL, per supplier) and `checks/t1_issues.py` (the 23 issues against SQL, idempotent).

### 2. Next-expiring lot API

SCO features: SCO inventory data, IRIS REST API.

```
GET /api/holiday/lots/next?item=PART003[&asOf=YYYY-MM-DD][&minDays=21]
```

- Returns the earliest-expiring lot that is not expired, does not expire within `minDays` calendar days (day 0 and day 21 are both skipped) and has stock available. `asOf` defaults to the data snapshot date 2026-12-11.
- No eligible lot: HTTP 200 with `"lot": null` and a `reason`. Unknown item: 404. Bad parameter: 400.
- The dataset has no lot numbers; a lot is one row of `SC_Data.ProductInventory` and its `uid` is the lot id.
- Code: `src/HolidayPromise/Lots.cls`. Check: `checks/t2_test.py` (all 24 items and 96 boundary calls against an independent Python implementation).

### 3. Humidity alerts

SCO features: Data Integration (interoperability production), Analytics Cube, Business KPI, Issue Management.

```
Open-Meteo (external)  ->  tools/humidity_collect.py (host)  ->  JSON file in external/humidity/in/
   ->  "Humidity File Service" (EnsLib.File.InboundAdapter)  ->  "Humidity Ingest Process"
   ->  table HolidayPromise_Data.HumidityReading  ->  rule  ->  SC_Data.Issue
                                                   ->  HumidityCube, LocationHumidityCube  ->  Business KPIs
```

- **Rule: sustained high humidity.** An issue is raised when relative humidity stays at or above the threshold for a minimum number of consecutive hours, counting past hourly values and the forecast, and the run is ongoing or ahead. Default: 85% for 12 hours, 24 hours of forecast.
- **Calibration.** `tools/humidity_calibrate.py` counts, on about 30 days of hourly history, how many episodes each threshold and duration would have raised: `docs/HUMIDITY_CALIBRATION.md`. 85% for 12 h gives 4 episodes in 30 days; a plain "humidity at or above 80%" rule would have fired 27 times.
- **Configurable** without code: `GET/PUT /api/holiday/humidity/config` (per location or `*`); status at `GET /api/holiday/humidity/status`.
- **Issue life cycle.** One open issue per location (`triggerType: externalEvent`, `impactedObjectType: Location`); it is updated while the condition lasts and closed (`noLongerValid`) when it ends.
- **Business KPIs on our own cubes**: `HighHumidityHoursShare` (share of hours at or above 85%) on `HumidityCube`, and `WarehouseSustainedHighHumidity` (locations in state High) on `LocationHumidityCube`. They are defined and read through the SCO KPI API.
- **If the weather source cannot be reached** (6 attempts), the collector generates a synthetic hourly series instead, so the rest of the pipeline can still be exercised. Those readings carry the source name `generated-fixture`; the collector output, the final line of `run_all.sh` and the humidity card on the dashboard all say that they are not real weather. `tools/humidity_collect.py --fixture` forces this path.
- **Assumption, stated plainly:** the readings are *outdoor* humidity at the warehouse coordinates from a public weather model. They stand in for storage conditions because the dataset has no in-warehouse sensor. The threshold is a calibration on one month of data, not a product quality limit. With a real sensor only the collector changes.
- The state depends on the weather when you run it. In our runs it was **Normal** (for example 4 hours in a row at or above 85%), so no humidity issue was open. That is the rule working, not a failure; lower the threshold through the config API to see an issue being raised and closed.
- Threshold profile (Embedded Python): `GET /api/holiday/humidity/profile?locationId=LOC-WARE-001[&thresholds=75,80,85,90][&minHours=12]` reads the stored hourly readings with `iris.sql.exec` and returns percentiles and, per candidate threshold, the hours at or above it, the longest unbroken run and the number of episodes that would have met the sustained rule. It is the in-database counterpart of the calibration in `docs/HUMIDITY_CALIBRATION.md`: Sam can see how often a rule would have fired before changing the configuration. Check: `checks/t3_profile_test.py`.
- Checks: `checks/t3_file_test.py` (file → production → table → issue, plus a malformed file and an unknown location), `checks/t3_test.py` (rule against an independent reference on 40 threshold/duration combinations; issue create, update, close, re-create), `checks/t3_kpi_test.py` (cubes and KPIs against SQL).

### 4. Warehouse dashboard

SCO features: Analytics Cube, Business KPI. The dashboard itself is a self-built single page.

```bash
SCO_PASSWORD='<superuser password>' python3 tools/dashboard_server.py     # http://localhost:8090/
```

- `dashboard/index.html` is one file with no external dependencies. `tools/dashboard_server.py` listens on localhost only and forwards the page's `/api/...` calls to SCO with the credentials from the environment, so the password is neither typed into the browser nor stored. It forwards GET requests and the read-only MDX query endpoint, nothing else.
- Nine cards; the footer of each card names its source (SCO Business KPI, IRIS BI cube query, or SQL through `/api/holiday`).
- Definitions: **late sales orders (213)** = not Closed and committed ship date before the snapshot date (FullShip 120, PartialShip 82, Open 11; 93 not yet shipped in full). **Expiry bands** = expired / 0–21 days / more than 21 days. **Closed revenue** = sum of `orderValue` of Closed sales orders, equal to the sum of their lines.
- Check: `checks/dashboard_reconcile.py` renders the page in headless Chromium, reads every figure from it (47 at the time of writing) and compares each with a value recomputed in Python from raw rows downloaded through the SCO Data API. Result table: `docs/DASHBOARD_RECONCILIATION.md`.

### 5. Promise Check (our addition)

Which open sales orders can be shipped from the stock on hand?

```
GET /api/holiday/promise/summary[?asOf=YYYY-MM-DD][&minDays=21]
GET /api/holiday/promise/check?order=<sales order uid>
```

- Only sales orders with status Open (400). Each order line (a gift basket) is exploded through the bill of materials into parts.
- The stock is shared: orders are served by committed ship date (then order date, then uid). A lot counts for an order only if more than 21 days of shelf life remain on the ship date. An order takes stock only if all its parts are covered, earliest-expiring usable lot first; otherwise it is "short" and takes nothing.
- Result at the snapshot date: **100 of 400 open orders are covered** (order value 9,293.14 of 41,361.88). The part most often missing is PART001 (70 on hand, demand 537).
- **This is the outcome of a priority rule, not the largest number of orders that could be shipped.** Serving the orders in another sequence covers a different number: for example 122 when the orders needing the least PART001 go first (`docs/PROMISE_CHECK_RECONCILIATION.md`, "Not a maximum"). We keep the committed ship date as the priority because that is the promise already made to the customer.
- A short order takes nothing and does not block the queue: later orders that can be covered are still promisable.
- **Inbound supply is shown as evidence, not allocated.** For a short part the API lists the supply shipments in transit (quantity, ETA, quantity due by the order's ship date) and the open purchase orders. For PART001: 2,448 units in transit with ETAs up to 2026-12-15, and 6,150 on open purchase orders. They are not allocated because an inbound lot has no expiration date yet, so the shelf-life rule cannot be applied to it. "Short" therefore means "not covered by today's stock", not "cannot be delivered". Assembly capacity is not modelled.
- Check: `checks/promise_test.py` compares the API with an independent Python implementation on all 400 orders, all 16 parts, two other parameter sets and four sample orders written out in full, plus boundary cases (past ship dates, the exact shelf-life day, no usable stock) and the inbound evidence against raw rows: `docs/PROMISE_CHECK_RECONCILIATION.md`.

## Design choices

**Why a self-built dashboard instead of an IRIS BI dashboard.** The contest lists "Dashboard" as a feature without naming a tool. We measured that SCO Business KPIs are not exposed as IRIS BI KPI data sources (`/api/deepsee/v3/SC/Info/KPIs` does not list them), so an IRIS BI dashboard could show the cubes but not the Business KPIs themselves; and three of Sam's cards (next lot, humidity rule state, promise check) are answers from REST APIs, not cube aggregates. A single page that calls the SCO KPI API, the IRIS BI query API and our REST API can put all of them on one screen and name the source on every card. The cost: it needs one small local process (`tools/dashboard_server.py`), because SCO's REST endpoints answer 401 without a login challenge, so a browser cannot sign in to them by itself. The analytics behind the page are SCO-native: built-in and custom IRIS BI cubes and six SCO Business KPIs.

**Why the weather readings enter through a file.** The task names Data Integration. The fetch from the internet runs on the host because the SCO container of the official setup has no outbound name resolution; inside IRIS the readings arrive through the interoperability production: a business service with the standard file inbound adapter, a business process, message tracing and the event log. A file drop is also the simplest contract for a real sensor gateway to meet later, and it lets the checks feed a malformed file and watch the production reject it. The same logic is reachable synchronously (`POST /api/holiday/humidity/readings`) for tests.

## Checks

`./run_all.sh` runs all of these; the last full run from a clean instance is in `logs/run_all/run_all_reset.txt`.

| Check | What it compares |
|---|---|
| `probe.sh` | containers healthy, 17 tables: SQL count = CSV rows, SCO REST answers |
| `checks/data_chain.sh` | 12 integrity checks on BOM, units and supplier links |
| `checks/t1_reconcile.py`, `checks/t1_issues.py` | supplier KPIs and KPI issues against SQL |
| `checks/t2_test.py` | lot API against an independent implementation, boundaries, errors |
| `checks/t3_file_test.py`, `checks/t3_test.py`, `checks/t3_kpi_test.py` | humidity: production file inbound, rule, issue life cycle, cubes and KPIs |
| `checks/t3_profile_test.py` | Embedded Python humidity profile against a calculation made from the raw rows |
| `checks/promise_test.py` | Promise Check against an independent implementation |
| `checks/dashboard_reconcile.py` | every figure on the rendered dashboard against raw rows |

## Things to know

- **The SCO production is extended.** Setup adds two business hosts (the humidity file service and process) to the configuration of the shipped production `SC.Core.BP.SCDefaultProduction`. No `SC.Core` code is changed, but the SCO documentation advises against modifying `SC.Core` classes, and the production class is one. After an SCO upgrade run `tools/deploy.sh` again.
- **Why the humidity issue is not an issue-generating KPI.** Measured on 1.7.3: after a KPI issue for an object has been closed, the same KPI never raises an issue for that object again, and `issueKpi` only works for `SC_Data` objects. Humidity comes back, so the issue is maintained by `HolidayPromise.Humidity`. Details and the other measured behaviours of the KPI API: `docs/notes-zh/INTROSPECTION.md` (in Chinese).
- **Snapshot date.** The dataset describes 2026-12-11; the lot API, the dashboard and the Promise Check use that date by default and accept `asOf`.
- **The weather source needs no API key.** No secret is stored in this repository.
- The first inventory API call right after a fresh load has returned HTTP 500 once in our runs; `probe.sh` retries it.

## Repository layout

| Path | Content |
|---|---|
| `run_all.sh`, `probe.sh` | one-command setup and verification |
| `src/HolidayPromise/` | ObjectScript: REST API, lot rule, humidity rule, production hosts, cubes, dashboard figures, Promise Check |
| `src/Probe/` | CSV loader for the contest dataset |
| `kpi/` | SCO Business KPI definitions (JSON) |
| `dashboard/`, `tools/dashboard_server.py` | the one-screen dashboard |
| `tools/` | deploy scripts, weather collector, calibration, REST client, video generator (`tools/video/`) |
| `checks/` | the checks listed above |
| `docs/` | reconciliation tables, humidity calibration, video script, screenshot |
| `docs/notes-zh/` | working notes in Chinese, kept as a dated record (research, measurements of SCO behaviour); this README is the reference |

## Bonus Table

Only bonuses that are actually in place are marked.

| Bonus Title | Added | Proof |
|---|---|---|
| Build Your Own Dataset | | |
| Business Intelligence Visualization | | |
| Embedded Python | + | `src/HolidayPromise/HumidityProfile.cls` (`[ Language = python ]`), served at `GET /api/holiday/humidity/profile`; check `checks/t3_profile_test.py` |
| Docker Container Usage | + | `./run_all.sh --reset` starts the official SCO containers and sets up the application; see "Quick start" |
| IPM Package Deployment | | |
| Online Demo | | |
| Implement an InterSystems Community Idea | | |
| Find a Bug in Supply Chain Orchestrator | | Not filed. Three reproducible reports are drafted in `docs/drafts/BUG_REPORTS.md` |
| Complete the Survey | | |
| First Article on Developer Community | | Not posted. Draft: `docs/drafts/ARTICLE_1.md` |
| Second Article on Developer Community | | Not posted. Draft: `docs/drafts/ARTICLE_2.md` |
| Video | | Prepared, not published: `docs/video/holiday-promise-check.mp4`, generated by `tools/video/make_video.py` (see `docs/VIDEO_SCRIPT.md`) |

## Sources

Only official material was used: the SCO documentation, the two official repositories named above and the contest announcement pages. No other contest entry was consulted.

## Evidence

The code of commit `ea92ead` was run three times in a row from a fresh clone, each time rebuilding the instance from nothing (`./run_all.sh --reset`), as a non-root user with UID 1234 and without `sudo`: 176 checks passed and none failed or were skipped in each run. Logs: `logs/final/`. The logs name that commit by the id it had before the commit messages were cleaned up (`50e4016`); `docs/SHA_MAP.md` maps old ids to new ones, the content is identical. Later commits add logs, regenerated reconciliation documents, the prepared video, the license and drafts; the last full run after them is in `logs/final/run_after_rewrite.txt`.

## License

MIT, see `LICENSE`. The SCO images, the official setup repository and the contest dataset are downloaded by the scripts from their owners and are not part of this repository; their own terms apply.

## AI disclosure

This application was developed with AI assistance (Claude). The application itself contains no AI or ML features; all logic is deterministic ObjectScript, SQL, and Embedded Python. The code was reviewed and verified by running the full 176-check test suite inside the container, which passes.
