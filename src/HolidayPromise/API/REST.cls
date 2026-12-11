/// REST API of the Holiday Promise Check tool.
/// Web application: /api/holiday (see HolidayPromise.Setup).
Class HolidayPromise.API.REST Extends %CSP.REST
{

Parameter CONTENTTYPE = "application/json";

Parameter CHARSET = "utf-8";

Parameter HandleCorsRequest = 0;

XData UrlMap [ XMLNamespace = "http://www.intersystems.com/urlmap" ]
{
<Routes>
<Route Url="/lots/next" Method="GET" Call="NextLot"/>
<Route Url="/humidity/readings" Method="POST" Call="PostHumidity"/>
<Route Url="/humidity/status" Method="GET" Call="GetHumidityStatus"/>
<Route Url="/humidity/config" Method="GET" Call="GetHumidityConfig"/>
<Route Url="/humidity/config" Method="PUT" Call="PutHumidityConfig"/>
<Route Url="/humidity/series" Method="GET" Call="GetHumiditySeries"/>
<Route Url="/humidity/profile" Method="GET" Call="GetHumidityProfile"/>
<Route Url="/dashboard/summary" Method="GET" Call="GetDashboardSummary"/>
<Route Url="/promise/summary" Method="GET" Call="GetPromiseSummary"/>
<Route Url="/promise/check" Method="GET" Call="GetPromiseCheck"/>
<Route Url="/health" Method="GET" Call="Health"/>
</Routes>
}

ClassMethod Health() As %Status
{
    set out={"status":"ok","defaultAsOf":(##class(HolidayPromise.Lots).#SNAPSHOTDATE),"defaultMinDays":(##class(HolidayPromise.Lots).#MINDAYS)}
    write out.%ToJSON()
    quit $$$OK
}

/// GET /lots/next?item=PART001[&asOf=YYYY-MM-DD][&minDays=21]
ClassMethod NextLot() As %Status
{
    set item=$get(%request.Data("item",1))
    set asOf=$get(%request.Data("asOf",1))
    set minDays=$get(%request.Data("minDays",1))
    set sc=##class(HolidayPromise.Lots).Next(item,asOf,minDays,.result,.httpStatus)
    set %response.Status=httpStatus
    write result.%ToJSON()
    quit $$$OK
}

/// POST /humidity/readings  (body: see HolidayPromise.Humidity.Ingest)
ClassMethod PostHumidity() As %Status
{
    try {
        set payload={}.%FromJSON(%request.Content)
    } catch ex {
        set %response.Status="400 Bad Request"
        write {"error":"request body is not valid JSON"}.%ToJSON()
        return $$$OK
    }
    set sc=##class(HolidayPromise.Humidity).Ingest(payload,.result,.httpStatus)
    set %response.Status=httpStatus
    write result.%ToJSON()
    quit $$$OK
}

/// GET /humidity/config[?locationId=LOC]  effective rule settings (location row, else "*", else built-in)
ClassMethod GetHumidityConfig() As %Status
{
    set loc=$get(%request.Data("locationId",1))
    do ##class(HolidayPromise.Data.HumidityConfig).Get(loc,.t,.h,.l,.origin)
    set out={"locationId":($select(loc="":"*",1:loc)),"configFrom":(origin)}
    do out.%Set("threshold",+t,"number"),out.%Set("minHours",+h,"number"),out.%Set("lookAheadHours",+l,"number")
    write out.%ToJSON()
    quit $$$OK
}

/// PUT /humidity/config  body {"locationId": "*" | uid, "threshold": 85, "minHours": 12, "lookAheadHours": 24, "note": "..."}
/// Missing numbers keep their current effective value. The rule is re-evaluated for the affected location.
ClassMethod PutHumidityConfig() As %Status
{
    try { set body={}.%FromJSON(%request.Content) } catch ex { set body="" }
    if '$isobject(body) { set %response.Status="400 Bad Request" write {"error":"request body is not valid JSON"}.%ToJSON() quit $$$OK }
    set loc=body.locationId
    if loc="" { set loc="*" }
    do ##class(HolidayPromise.Data.HumidityConfig).Get(loc,.t,.h,.l)
    if body.%IsDefined("threshold") { set t=body.threshold }
    if body.%IsDefined("minHours") { set h=body.minHours }
    if body.%IsDefined("lookAheadHours") { set l=body.lookAheadHours }
    if ('$isvalidnum(t))||(t<0)||(t>100)||(h'?1.3N)||(h<1)||(h>168)||(l'?1.2N)||(l>72) {
        set %response.Status="400 Bad Request"
        write {"error":"threshold must be 0..100, minHours 1..168, lookAheadHours 0..72"}.%ToJSON()
        quit $$$OK
    }
    set sc=##class(HolidayPromise.Data.HumidityConfig).Put(loc,t,h,l,body.note)
    if $$$ISERR(sc) { set %response.Status="400 Bad Request" write {"error":($system.Status.GetErrorText(sc))}.%ToJSON() quit $$$OK }
    set out={"locationId":(loc),"saved":true,"evaluations":[]}
    do out.%Set("threshold",+t,"number"),out.%Set("minHours",+h,"number"),out.%Set("lookAheadHours",+l,"number")
    set rs=##class(%SQL.Statement).%ExecDirect(,"SELECT DISTINCT %EXACT(locationId) AS loc FROM HolidayPromise_Data.HumidityReading")
    while rs.%Next() {
        continue:(loc'="*")&&(rs.%Get("loc")'=loc)
        do ##class(HolidayPromise.Humidity).Evaluate(rs.%Get("loc"),"","",.eval)
        set eval.locationId=rs.%Get("loc")
        do out.evaluations.%Push(eval)
    }
    write out.%ToJSON()
    quit $$$OK
}

/// GET /humidity/status[?locationId=LOC]  latest evaluation per location plus the open issue, if any
ClassMethod GetHumidityStatus() As %Status
{
    set loc=$get(%request.Data("locationId",1))
    set out=[]
    set rs=##class(%SQL.Statement).%ExecDirect(,"SELECT %ID AS id FROM HolidayPromise_Data.HumidityStatus WHERE (? IS NULL OR locationId=?) ORDER BY locationId",loc,loc)
    while rs.%Next() {
        set st=##class(HolidayPromise.Data.HumidityStatus).%OpenId(rs.%Get("id"))
        set o={"locationId":(st.locationId),"state":(st.state),"phase":(st.phase),"source":(st.source),"issueUid":(st.issueUid)}
        set o.evaluatedAt=$translate(st.evaluatedAt," ","T")_"Z",o.currentAt=$translate(st.currentAt," ","T")_"Z"
        do o.%Set("currentHumidity",+st.currentHumidity,"number"),o.%Set("currentRunHours",+st.currentRunHours,"number")
        do o.%Set("threshold",+st.threshold,"number"),o.%Set("minHours",+st.minHours,"number"),o.%Set("lookAheadHours",+st.lookAheadHours,"number")
        if st.state="High" {
            do o.%Set("sustainedHours",+st.sustainedHours,"number"),o.%Set("peakHumidity",+st.peakHumidity,"number")
            set o.sustainedStart=$translate(st.sustainedStart," ","T")_"Z",o.sustainedEnd=$translate(st.sustainedEnd," ","T")_"Z"
        }
        set o.assumption="outdoor humidity at the location coordinates, used as a proxy for storage conditions"
        do out.%Push(o)
    }
    write out.%ToJSON()
    quit $$$OK
}

/// GET /dashboard/summary[?asOf=YYYY-MM-DD]  SQL-backed dashboard figures (late orders, closed revenue, expiry bands)
ClassMethod GetDashboardSummary() As %Status
{
    set sc=##class(HolidayPromise.Dashboard).Summary($get(%request.Data("asOf",1)),.result,.httpStatus)
    set %response.Status=httpStatus
    write result.%ToJSON()
    quit $$$OK
}

/// GET /humidity/series?locationId=LOC[&hours=168]
ClassMethod GetHumiditySeries() As %Status
{
    set hours=$get(%request.Data("hours",1),168)
    if (hours'?1.4N)||(hours<1) { set hours=168 }
    set sc=##class(HolidayPromise.Dashboard).HumiditySeries($get(%request.Data("locationId",1)),hours,.result)
    write result.%ToJSON()
    quit $$$OK
}

/// GET /humidity/profile?locationId=UID[&thresholds=75,80,85,90][&minHours=12]  Embedded Python profile of the stored hourly readings
ClassMethod GetHumidityProfile() As %Status
{
    set loc=$get(%request.Data("locationId",1)),thr=$get(%request.Data("thresholds",1),"75,80,85,90"),hrs=$get(%request.Data("minHours",1),12)
    if (loc="")||(thr'?1.3N.1(1"."1.2N).(1","1.3N.1(1"."1.2N)))||(hrs'?1.3N)||(hrs<1) {
        set %response.Status="400 Bad Request"
        write {"error":"locationId is required; thresholds is a comma-separated list of percentages; minHours is a positive integer"}.%ToJSON()
        quit $$$OK
    }
    write ##class(HolidayPromise.HumidityProfile).Profile(loc,thr,+hrs)
    quit $$$OK
}

/// GET /promise/summary[?asOf=YYYY-MM-DD][&minDays=21]  allocation of the stock on hand to all open sales orders
ClassMethod GetPromiseSummary() As %Status
{
    set sc=##class(HolidayPromise.Promise).Summary($get(%request.Data("asOf",1)),$get(%request.Data("minDays",1)),.result,.httpStatus)
    set %response.Status=httpStatus
    write result.%ToJSON()
    quit $$$OK
}

/// GET /promise/check?order=UID[&asOf=YYYY-MM-DD][&minDays=21]  one open sales order: parts needed, lots taken, shortages
ClassMethod GetPromiseCheck() As %Status
{
    set sc=##class(HolidayPromise.Promise).Check($get(%request.Data("order",1)),$get(%request.Data("asOf",1)),$get(%request.Data("minDays",1)),.result,.httpStatus)
    set %response.Status=httpStatus
    write result.%ToJSON()
    quit $$$OK
}

}
