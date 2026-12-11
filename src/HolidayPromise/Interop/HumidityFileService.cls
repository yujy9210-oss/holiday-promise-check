/// Inbound file service: picks up humidity readings files (*.json) dropped by the external collector
/// and sends them to the ingest process. This is the Data Integration entry point of task 3.
Class HolidayPromise.Interop.HumidityFileService Extends Ens.BusinessService
{

Parameter ADAPTER = "EnsLib.File.InboundAdapter";

Property TargetConfigName As Ens.DataType.ConfigName [ InitialExpression = "Humidity Ingest Process" ];

Parameter SETTINGS = "TargetConfigName:Basic:selector?context={Ens.ContextSearch/ProductionItems?targets=1&productionName=@productionId}";

Method OnProcessInput(pInput As %Stream.Object, Output pOutput As %RegisteredObject) As %Status
{
    set req=##class(HolidayPromise.Interop.HumidityRequest).%New()
    set req.FileName=##class(%File).GetFilename(pInput.Filename)
    set sc=req.Payload.CopyFrom(pInput)
    if $$$ISERR(sc) quit sc
    quit ..SendRequestAsync(..TargetConfigName,req)
}

}
