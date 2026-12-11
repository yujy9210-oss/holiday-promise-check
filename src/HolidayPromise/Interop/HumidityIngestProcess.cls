/// Business process: stores the readings and keeps the humidity issue in step (HolidayPromise.Humidity).
Class HolidayPromise.Interop.HumidityIngestProcess Extends Ens.BusinessProcess [ ClassType = persistent ]
{

Method OnRequest(pRequest As HolidayPromise.Interop.HumidityRequest, Output pResponse As HolidayPromise.Interop.HumidityResponse) As %Status
{
    set pResponse=##class(HolidayPromise.Interop.HumidityResponse).%New()
    try {
        set payload={}.%FromJSON(pRequest.Payload)
    } catch ex {
        set pResponse.HttpStatus="400 Bad Request",pResponse.Result="{""error"":""file is not valid JSON""}"
        $$$LOGERROR("Humidity file "_pRequest.FileName_" is not valid JSON")
        return $$$OK
    }
    set sc=##class(HolidayPromise.Humidity).Ingest(payload,.result,.httpStatus)
    if $$$ISERR(sc) quit sc
    set pResponse.HttpStatus=httpStatus,pResponse.Result=$extract(result.%ToJSON(),1,4000)
    if $isobject(result.readings) { set pResponse.Inserted=result.readings.inserted,pResponse.Updated=result.readings.updated,pResponse.Rejected=result.readings.rejected }
    if $isobject(result.evaluation) { set pResponse.IssueAction=result.evaluation.issueAction,pResponse.IssueUid=result.evaluation.issueUid }
    if httpStatus'="200 OK" { $$$LOGWARNING("Humidity file "_pRequest.FileName_": "_pResponse.Result) }
    else { $$$LOGINFO("Humidity file "_pRequest.FileName_": "_pResponse.Result) }
    quit $$$OK
}

}
