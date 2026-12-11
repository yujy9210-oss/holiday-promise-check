/// Humidity ingestion and alerting (contest task 3).
/// Ingest() stores readings pushed by the collector; Evaluate() opens, refreshes or closes one
/// SC_Data.Issue per location when the peak humidity in the look-ahead window crosses the threshold.
Class HolidayPromise.Humidity Extends %RegisteredObject
{

/// Relative humidity (percent) at or above which an issue is raised.
Parameter THRESHOLD = 80;

/// Hours after the latest observed reading that forecast readings are considered.
Parameter LOOKAHEADHOURS = 24;

Parameter TRIGGEROBJECT = "HumidityHigh";

/// payload: {"locationId": "...", "source": "...", "readings": [{"observedAt": "YYYY-MM-DDTHH:MM[:SS]", "kind": "current|forecast", "relativeHumidity": n, "temperatureC": n}]}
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
        if (ts'?4N1"-"2N1"-"2N1" "2N1":"2N1":"2N)||(rh="")||('$isvalidnum(rh))||(rh<0)||(rh>100)||((r.kind'="current")&&(r.kind'="forecast")) { set rejected=rejected+1 continue }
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
    set sc=..Evaluate(locationId,payload.threshold,.eval)
    set result.evaluation=eval
    quit sc
}

/// Decide whether the location has a humidity problem and keep exactly one open issue in step with that.
ClassMethod Evaluate(locationId As %String, threshold As %String = "", Output eval As %DynamicObject) As %Status
{
    set eval={}
    if threshold="" { set threshold=..#THRESHOLD }
    set eval.threshold=+threshold,eval.lookAheadHours=..#LOOKAHEADHOURS
    // reference time = latest observed ("current") reading, not the system clock
    set (refTime,refRh,source)=""
    &sql(SELECT TOP 1 observedAt, relativeHumidity, source INTO :refTime, :refRh, :source FROM HolidayPromise_Data.HumidityReading
         WHERE locationId=:locationId AND kind='current' ORDER BY observedAt DESC)
    if SQLCODE'=0 { set eval.status="no current reading" quit $$$OK }
    set until=$system.SQL.Functions.DATEADD("hh",..#LOOKAHEADHOURS,refTime)
    set (peakRh,peakAt,peakKind)=""
    &sql(SELECT TOP 1 relativeHumidity, observedAt, kind INTO :peakRh, :peakAt, :peakKind FROM HolidayPromise_Data.HumidityReading
         WHERE locationId=:locationId AND ((kind='current' AND observedAt=:refTime) OR (kind='forecast' AND observedAt>:refTime AND observedAt<=:until))
         ORDER BY relativeHumidity DESC, observedAt ASC)
    do eval.%Set("currentHumidity",+refRh,"number")
    set eval.currentAt=$translate(refTime," ","T")_"Z"
    do eval.%Set("peakHumidity",+peakRh,"number")
    set eval.peakAt=$translate(peakAt," ","T")_"Z",eval.peakKind=peakKind
    set high=(peakRh'<threshold)
    do eval.%Set("humidityHigh",high,"boolean")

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
        set issue.description=$extract("Humidity "_(+peakRh)_"% "_$select(peakKind="forecast":"forecast",1:"observed")_" at "_locationId_" ("_$extract(peakAt,1,16)_" UTC), threshold "_(+threshold)_"%",1,128)
        set issue.severity=$select(peakRh'<90:3,1:2)
        set issue.urgency=$select(peakKind="current":3,1:2)
        set data={"currentHumidity":(+refRh),"currentAt":(eval.currentAt),"peakHumidity":(+peakRh),"peakAt":(eval.peakAt),"peakKind":(peakKind),"threshold":(+threshold),"source":(source)}
        set issue.issueData=data.%ToJSON()
        set sc=issue.%Save()
        if $$$ISERR(sc) { set eval.issueAction="failed",eval.error=$system.Status.GetErrorText(sc) quit $$$OK }
        set eval.issueUid=issue.uid
    } elseif issueUid'="" {
        set issue=##class(SC.Data.Issue).uidIndexOpen(issueUid)
        set issue.status="closed",issue.resolutionType="noLongerValid",issue.closeTime=$zdatetime($ztimestamp,3,1)
        set issue.resolutionNote="Peak humidity "_(+peakRh)_"% is below the threshold "_(+threshold)_"%"
        set sc=issue.%Save()
        if $$$ISERR(sc) { set eval.issueAction="failed",eval.error=$system.Status.GetErrorText(sc) quit $$$OK }
        set eval.issueAction="closed",eval.issueUid=issueUid
    } else {
        set eval.issueAction="none"
    }
    quit $$$OK
}

ClassMethod Fail(ByRef result As %DynamicObject, ByRef httpStatus As %String, status As %String, message As %String) As %Status
{
    set httpStatus=status
    set result={"error":(message)}
    quit $$$OK
}

}
