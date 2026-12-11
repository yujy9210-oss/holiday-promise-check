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

}
