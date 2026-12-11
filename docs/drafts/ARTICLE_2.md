# Article draft 2 (not published)

Status: **draft, not posted.** Intended place: InterSystems Developer Community. Figures marked "at the time of writing" depend on the weather and must be refreshed before posting.

---

## A humidity alert that does not cry wolf: file inbound, a sustained rule and Business KPIs on your own cube

One task of the Holiday Rush contest asks for an alert when the warehouse gets too humid. The obvious version takes ten minutes: fetch a reading, compare it with 80 percent, create an issue. We built that first, ran it against a month of history and got 27 alerts in 30 days. Nobody reads the 27th alert.

This article describes the version we kept, on InterSystems Supply Chain Orchestrator (SCO) Community Edition 2026.1-1.7.3.

### The path of a reading

1. A collector on the host asks a public weather service for the relative humidity at the warehouse location and writes one JSON file.
2. A file service in the SCO production (`EnsLib.File.InboundAdapter`) picks the file up and sends it to a business process.
3. The process stores the readings in a table and evaluates the rule.
4. If the rule is met, an SCO issue is created for the location; while it stays met the issue is updated; when it ends the issue is closed.

Why a file and not a direct HTTP call from IRIS? The SCO container in our setup has no DNS, so the call has to be made outside. A file drop is also the honest shape of the problem: a real sensor gateway would write files or post messages, and only the collector would change. Every file leaves a message trace in the production.

One caveat that belongs in the first paragraph of any demo: this is **outdoor** humidity used as a stand-in for a warehouse sensor. If the weather service cannot be reached, the collector loads a generated series and says so on every screen that shows the reading.

### The rule

An alert is raised when relative humidity stays at or above a threshold for a number of consecutive hours, counting observed hours and the forecast for the next 24 hours. The default is 85 percent for 12 hours. Both values are configuration, per location, through a REST call.

On 30 days of history for our location, an instantaneous threshold of 80 percent gave 27 alerts; 85 percent for 12 hours gave 4. *(at the time of writing)*

To choose the values without leaving the database, an Embedded Python method reads the stored readings with `iris.sql.exec` and returns, for each candidate threshold, the hours at or above it, the longest unbroken run and the number of episodes that would have met the rule:

```
GET /api/holiday/humidity/profile?locationId=LOC-WARE-001&thresholds=75,80,85,90&minHours=12
```

### Business KPIs on a cube of your own

We wanted the readings in SCO's own KPI framework, not only in a table. What we measured:

- An SCO Business KPI can point at a cube you define yourself. Definition, value and expansion by dimension all work through the KPI API.
- `kpi/listings` and issue KPIs need a base object from `SC_Data`. On a custom table they answer with a server error.
- An issue created by an issue KPI and then closed is not created again when the condition returns. For a condition that comes and goes, such as humidity, that rules the issue KPI out.

So the two humidity KPIs are for monitoring (share of hours at or above 85 percent; number of locations in state High), and the issue itself is created by the application with `triggerType: externalEvent`. We would rather say that plainly than present a KPI issue that works once.

### Two production pitfalls

- `Ens.Config.Production.SaveToClass()` is an instance method. Called as a class method it fails with `<METHOD DOES NOT EXIST>`, and a second run of the same setup hides the failure because the hosts are already in the configuration.
- Drop the reference to the configuration object before calling `Ens.Director.UpdateProduction()`, otherwise the update stops with `<INVALID OREF>`.

Both only showed up on a clean rebuild, which is the reason the repository rebuilds from nothing in its main script.

### Checking it

The rule is compared with an independent reference on 40 combinations of threshold and duration; the file path is tested end to end, including a malformed file and an unknown location; cubes and KPIs are compared with SQL. All of it runs in the one command that builds the application.

Repository: <https://github.com/yujy9210-oss/holiday-promise-check> *(private until the team publishes it)*.
