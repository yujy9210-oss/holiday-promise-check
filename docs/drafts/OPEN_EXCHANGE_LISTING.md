# Open Exchange listing draft (not submitted)

Status: **draft. Nothing has been submitted, published or applied for.**

| Field | Text |
|---|---|
| Name | Holiday Promise Check |
| Short description | A warehouse desk on Supply Chain Orchestrator: supplier on-time KPIs, next-lot API, humidity alerts through an interoperability production, and a check of which open orders today's stock can really cover. |
| Repository | https://github.com/yujy9210-oss/holiday-promise-check |
| License | MIT |
| Products | InterSystems Supply Chain Orchestrator Community Edition 2026.1-1.7.3, InterSystems IRIS (Interoperability, IRIS BI, REST, Embedded Python) |
| Deployment | Docker (official SCO containers, one script) |
| Category / tags | Supply chain, Analytics, Interoperability, REST API, Embedded Python, Docker |
| Contest | InterSystems Programming Contest: Holiday Rush Supply Chain |
| Video | to be added after upload (`docs/video/holiday-promise-check.mp4`, 2 min 42 s) |
| Articles | to be added after posting (`docs/drafts/ARTICLE_1.md`, `ARTICLE_2.md`) |

## Long description

Sam runs the CrunchCo warehouse in the holiday rush. Holiday Promise Check puts on one screen what Sam needs to decide today.

- **Supplier performance.** SCO Business KPIs on the built-in shipment cube, against the committed and the requested arrival time side by side, expandable by supplier, carrier and month. Late inbound shipments become SCO issues.
- **Next lot to use.** A REST API returns the earliest-expiring lot of an item and skips expired lots and lots that expire within 21 days.
- **Humidity alerts.** Readings from an external weather service enter through a file service in the SCO production. The rule is sustained humidity (85 % for 12 hours by default, configurable per location), calibrated on a month of history. An Embedded Python profile shows how often a candidate rule would have fired.
- **Promise Check.** Open orders are exploded through the bill of materials and served by committed ship date from shared stock, counting only lots that are still fresh on the ship date. 100 of the 400 open orders in the dataset are covered; the bottleneck part and the inbound supply for it are shown.
- **One screen, every number checked.** Each card names its data source. One command starts SCO, loads the contest dataset, sets everything up and runs 176 comparisons against independent calculations.

Humidity is outdoor humidity used as a stand-in for a warehouse sensor; if the weather service cannot be reached a generated series is loaded and labelled as such.

## Bonuses to claim (only what is in place)

Copy from the Bonus Table in `README.md` at the time of submission. At the time of this draft: Docker Container Usage, Embedded Python. Bug report, articles and video become claimable only after they are filed, posted and uploaded.
