/// Humidity ingestion and alerting (contest task 3).
/// Ingest() stores readings delivered by the collector; Evaluate() applies the sustained-high-humidity rule
/// and opens, refreshes or closes one SC_Data.Issue per location.
///
/// Rule: an issue is raised when relative humidity stays at or above the threshold for at least minHours
/// consecutive hours, counting observed hours up to now plus forecast hours inside the look-ahead window,
/// and that run is still going on now or lies ahead. Settings: HolidayPromise.Data.HumidityConfig.
///
/// Why the issue is written here and not by an issue-generating KPI: SCO 1.7.3 never raises a KPI issue
/// again for the same KPI and object once an earlier one was closed (measured, see docs/notes-zh/INTROSPECTION.md),
/// and humidity comes back. The Business KPIs on the humidity cubes are therefore used for monitoring only.
///
/// Assumption (demo): the readings are OUTDOOR humidity at the warehouse coordinates from a public
/// weather source. They are a proxy for storage conditions, not a measurement inside the warehouse.
Class HolidayPromise.Humidity Extends %RegisteredObject
{

/// Hours of history examined to find the start of a run that is still going on.
Parameter HISTORYHOURS = 168;

Parameter TRIGGEROBJECT = "HumidityHigh";

/// Optional one-off rule overrides in the payload (not persisted): "threshold", "minHours".
/// payload: {"locationId": "...", "source": "...", "readings": [{"observedAt": "YYYY-MM-DDTHH:MM[:SS]", "kind": "current|hourly|forecast", "relativeHumidity": n, "temperatureC": n}]}
ClassMethod Ingest(payload As %DynamicObject, Output result As %DynamicObject, Output httpStatus As %String) As %Status
{
    set result={},httpStatus="200 OK"
    set locationId=payload.locationId,source=payload.source
    if (locationId="")||(source="")||('$isobject(payload.readings)) { quit ..Fail(.result,.httpStatus,"400 Bad Request","locationId, source and readings are required") }
    set rs=##class(%SQL.Statement).%ExecDirect(,"SELECT uid FROM SC_Data.Location WHERE uid=?",locationId)
    if 'rs.%Next() { quit ..Fail(.result,.httpStatus,"404 Not Found","unknown location '"_locationId_"'") }
    set locationId=rs.%Get("uid")
    set (inserted,updated,rejected)=0
    set now=$zdatetime($ztimestamp,3,1)
    set it=payload.readings.%GetIterator()
    while it.%GetNext(.k,.r) {
        set ts=$translate($extract(r.observedAt,1,19),"T"," ")
        if ts?4N1"-"2N1"-"2N1" "2N1":"2N { set ts=ts_":00" }
        set rh=r.relativeHumidity
        if (ts'?4N1"-"2N1"-"2N1" "2N1":"2N1":"2N)||(rh="")||('$isvalidnum(rh))||(rh<0)||(rh>100)||((r.kind'="current")&&(r.kind'="hourly")&&(r.kind'="forecast")) { set rejected=rejected+1 continue }
        set id="",kind=r.kind
        &sql(SELECT ID INTO :id FROM HolidayPromise_Data.HumidityReading WHERE locationId=:locationId AND kind=:kind AND observedAt=:ts)
        if SQLCODE=0 { set obj=##class(HolidayPromise.Data.HumidityReading).%OpenId(id),updated=updated+1 }
        else { set obj=##class(HolidayPromise.Data.HumidityReading).%New(),inserted=inserted+1 }
        set obj.locationId=locationId,obj.observedAt=ts,obj.kind=r.kind,obj.relativeHumidity=rh,obj.source=source,obj.fetchedAt=now
        set obj.temperatureC=r.temperatureC
        set sc=obj.%Save()
        if $$$ISERR(sc) { set rejected=rejected+1 if id="" { set inserted=inserted-1 } else { set updated=updated-1 } }
    }
    set result.locationId=locationId,result.source=source
    set result.readings={"inserted":(inserted),"updated":(updated),"rejected":(rejected)}
    set sc=..Evaluate(locationId,payload.threshold,payload.minHours,.eval)
    set result.evaluation=eval
    quit sc
}

/// Apply the rule to the stored readings of one location and keep exactly one open issue in step with it.
/// threshold / minHours: one-off overrides; empty = configured values.
ClassMethod Evaluate(locationId As %String, threshold As %String = "", minHours As %String = "", Output eval As %DynamicObject) As %Status
{
    set eval={}
    do ##class(HolidayPromise.Data.HumidityConfig).Get(locationId,.cfgT,.cfgH,.lookAhead,.origin)
    if threshold="" { set threshold=cfgT }
    if minHours="" { set minHours=cfgH }
    set threshold=+threshold,minHours=+minHours\1
    if minHours<1 { set minHours=1 }
    do eval.%Set("threshold",threshold,"number")
    do eval.%Set("minHours",minHours,"number")
    do eval.%Set("lookAheadHours",+lookAhead,"number")
    set eval.configFrom=origin
    // reference time = latest observed reading, not the system clock
    set (refTime,refRh,source)=""
    &sql(SELECT TOP 1 observedAt, relativeHumidity, source INTO :refTime, :refRh, :source FROM HolidayPromise_Data.HumidityReading
         WHERE locationId=:locationId AND kind='current' ORDER BY observedAt DESC)
    if SQLCODE'=0 { set eval.status="no current reading" quit $$$OK }
    do eval.%Set("currentHumidity",+refRh,"number")
    set eval.currentAt=$translate(refTime," ","T")_"Z"
    set refKey=..HourKey(refTime),firstKey=refKey-..#HISTORYHOURS,lastKey=refKey+lookAhead
    // hourly series: past hours from "hourly" readings, future hours from "forecast" readings
    set rs=##class(%SQL.Statement).%ExecDirect(,"SELECT observedAt, kind, relativeHumidity FROM HolidayPromise_Data.HumidityReading WHERE locationId=? AND kind IN ('hourly','forecast') AND observedAt>=? AND observedAt<=?",locationId,..KeyTime(firstKey),..KeyTime(lastKey))
    while rs.%Next() {
        set key=..HourKey(rs.%Get("observedAt")),kind=$zconvert(rs.%Get("kind"),"L")
        if kind="hourly" { set val(key)=+rs.%Get("relativeHumidity") }
        elseif (key>refKey)&&('$data(val(key))) { set val(key)=+rs.%Get("relativeHumidity") }
    }
    // the latest observation stands in for its own hour when the source has no hourly value for it yet
    if '$data(val(refKey)) { set val(refKey)=+refRh }
    // runs of consecutive hours at or above the threshold; a missing hour ends a run
    set (runStart,qStart,qEnd)="",currentRun=0
    for key=firstKey:1:lastKey+1 {
        set hit=$select(key>lastKey:0,'$data(val(key)):0,1:val(key)'<threshold)
        if hit { set:runStart="" runStart=key continue }
        if runStart'="" {
            set runEnd=key-1
            if (runStart'>refKey)&&(runEnd'<refKey) { set currentRun=refKey-runStart+1 }
            if (qStart="")&&(runEnd'<refKey)&&((runEnd-runStart+1)'<minHours) { set qStart=runStart,qEnd=runEnd }
            set runStart=""
        }
    }
    do eval.%Set("currentRunHours",currentRun,"number")
    set high=(qStart'="")
    do eval.%Set("humidityHigh",high,"boolean")
    set (peakRh,peakKey,phase,hours)="",phase="none"
    if high {
        set hours=qEnd-qStart+1,observed=$select(qStart>refKey:0,1:refKey-qStart+1)
        for key=qStart:1:qEnd { if (peakRh="")||(val(key)>peakRh) { set peakRh=val(key),peakKey=key } }
        set phase=$select(observed'<minHours:"ongoing",observed>0:"developing",1:"forecast")
        set sustained={"start":(..KeyTime(qStart,1)),"end":(..KeyTime(qEnd,1)),"phase":(phase)}
        do sustained.%Set("hours",hours,"number")
        do sustained.%Set("observedHours",observed,"number")
        do sustained.%Set("forecastHours",hours-observed,"number")
        do sustained.%Set("peakHumidity",peakRh,"number")
        set sustained.peakAt=..KeyTime(peakKey,1)
        set eval.sustained=sustained
    }

    set issueUid="",trigger=..#TRIGGEROBJECT
    &sql(SELECT TOP 1 uid INTO :issueUid FROM SC_Data.Issue WHERE triggerType='externalEvent' AND triggerObjectId=:trigger
         AND impactedObjectType='Location' AND impactedObjectId=:locationId AND status='open' ORDER BY ID DESC)
    if high {
        if issueUid="" {
            set issue=##class(SC.Data.Issue).%New()
            set issue.uid=$system.Util.CreateGUID()
            set issue.triggerType="externalEvent",issue.triggerObjectId=..#TRIGGEROBJECT
            set issue.impactedObjectType="Location",issue.impactedObjectId=locationId
            set issue.issueCategory="Humidity",issue.status="open",issue.source=source
            set eval.issueAction="created"
        } else {
            set issue=##class(SC.Data.Issue).uidIndexOpen(issueUid)
            set eval.issueAction="updated"
        }
        // description is limited to 128 characters in the SCO data model
        set issue.description=$extract("Humidity >="_threshold_"% for "_hours_"h ("_phase_") at "_locationId_" from "_$extract(..KeyTime(qStart),1,16)_" UTC, peak "_peakRh_"%, rule "_minHours_"h",1,128)
        set issue.severity=$select((peakRh'<95)||(hours'<24):3,1:2)
        set issue.urgency=$select(phase="ongoing":3,1:2)
        set data={"rule":"sustained","threshold":(threshold),"minHours":(minHours),"hours":(hours),"phase":(phase),"start":(sustained.start),"end":(sustained.end),"peakHumidity":(peakRh),"currentHumidity":(+refRh),"currentAt":(eval.currentAt),"source":(source),"assumption":"outdoor humidity as proxy"}
        set issue.issueData=data.%ToJSON()
        set sc=issue.%Save()
        if $$$ISERR(sc) { set eval.issueAction="failed",eval.error=$system.Status.GetErrorText(sc) quit $$$OK }
        set eval.issueUid=issue.uid
    } elseif issueUid'="" {
        set issue=##class(SC.Data.Issue).uidIndexOpen(issueUid)
        set issue.status="closed",issue.resolutionType="noLongerValid",issue.closeTime=$zdatetime($ztimestamp,3,1)
        set issue.resolutionNote="No current or forecast run of "_minHours_"h at >="_threshold_"% (current run "_currentRun_"h, humidity "_(+refRh)_"%)"
        set sc=issue.%Save()
        if $$$ISERR(sc) { set eval.issueAction="failed",eval.error=$system.Status.GetErrorText(sc) quit $$$OK }
        set eval.issueAction="closed",eval.issueUid=issueUid
    } else {
        set eval.issueAction="none"
    }

    // one status row per location (dashboard card and humidity cube read this)
    set st=##class(HolidayPromise.Data.HumidityStatus).LocationKeyOpen(locationId)
    if '$isobject(st) { set st=##class(HolidayPromise.Data.HumidityStatus).%New(),st.locationId=locationId }
    set st.state=$select(high:"High",1:"Normal"),st.phase=phase,st.evaluatedAt=$zdatetime($ztimestamp,3,1)
    set st.currentHumidity=+refRh,st.currentAt=refTime,st.currentRunHours=currentRun
    set st.sustainedHours=hours,st.sustainedStart=$select(high:..KeyTime(qStart),1:""),st.sustainedEnd=$select(high:..KeyTime(qEnd),1:"")
    set st.peakHumidity=peakRh,st.threshold=threshold,st.minHours=minHours,st.lookAheadHours=lookAhead
    set st.issueUid=$select(high:eval.issueUid,1:""),st.source=source
    set sc=st.%Save()
    if $$$ISERR(sc) { set eval.statusError=$system.Status.GetErrorText(sc) }
    do ..SyncCubes()
    quit $$$OK
}

/// Bring the humidity cubes up to date right away (they are small); the Business KPIs read the cubes.
/// HumidityCube follows the readings table (DSTIME); LocationHumidityCube has one fact per location and
/// is rebuilt, because its source rows (SC_Data.Location) do not change when the humidity state does.
ClassMethod SyncCubes()
{
    try {
        if ##class(%DeepSee.Utils).%CubeExists("HumidityCube") { do ##class(%DeepSee.Utils).%SynchronizeCube("HumidityCube",0) }
        if ##class(%DeepSee.Utils).%CubeExists("LocationHumidityCube") { do ##class(%DeepSee.Utils).%BuildCube("LocationHumidityCube",0,0) }
    } catch ex { }
}

/// Whole hours since the $HOROLOG epoch for a "YYYY-MM-DD HH:MM:SS" timestamp.
ClassMethod HourKey(ts As %String) As %Integer [ CodeMode = expression ]
{
(+$zdatetimeh(ts,3)*24)+($piece($zdatetimeh(ts,3),",",2)\3600)
}

/// Timestamp of an hour key; iso=1 gives YYYY-MM-DDTHH:MM:SSZ.
ClassMethod KeyTime(key As %Integer, iso As %Boolean = 0) As %String
{
    set ts=$zdatetime((key\24)_","_((key#24)*3600),3)
    quit $select(iso:$translate(ts," ","T")_"Z",1:ts)
}

ClassMethod Fail(ByRef result As %DynamicObject, ByRef httpStatus As %String, status As %String, message As %String) As %Status
{
    set httpStatus=status
    set result={"error":(message)}
    quit $$$OK
}

}
