/// One-time setup for the Holiday Promise Check tool. Run from the SC namespace:
///   do ##class(HolidayPromise.Setup).Run()
Class HolidayPromise.Setup Extends %RegisteredObject
{

Parameter WEBAPP = "/api/holiday";

ClassMethod Run() As %Status
{
    set sc=..WebApp()
    write "web application ",..#WEBAPP,": ",$select($$$ISOK(sc):"OK",1:$system.Status.GetErrorText(sc)),!
    quit:$$$ISERR(sc) sc
    set sc=..Production()
    write "production hosts: ",$select($$$ISOK(sc):"OK",1:$system.Status.GetErrorText(sc)),!
    quit sc
}

/// Create (or update) the REST web application, password authentication only.
ClassMethod WebApp() As %Status
{
    set ns=$namespace
    new $namespace
    set $namespace="%SYS"
    set props("NameSpace")=ns
    set props("DispatchClass")="HolidayPromise.API.REST"
    set props("AutheEnabled")=32
    set props("Enabled")=1
    set props("Description")="Holiday Promise Check REST API"
    if ##class(Security.Applications).Exists(..#WEBAPP) { quit ##class(Security.Applications).Modify(..#WEBAPP,.props) }
    quit ##class(Security.Applications).Create(..#WEBAPP,.props)
}

/// Directory (inside the SCO container) the collector drops humidity files into.
Parameter HUMIDITYDIR = "/external/humidity";

/// Add the humidity file service and ingest process to the running supply chain production (idempotent).
ClassMethod Production() As %Status
{
    set sc=##class(Ens.Director).GetProductionStatus(.prodName,.state)
    quit:$$$ISERR(sc) sc
    if prodName="" { quit $$$ERROR($$$GeneralError,"no production is configured in this namespace") }
    for sub="in","archive","work" { do ##class(%File).CreateDirectoryChain(..#HUMIDITYDIR_"/"_sub) }
    set prod=##class(Ens.Config.Production).%OpenId(prodName)
    set changed=0
    for i=1:1:prod.Items.Count() { set have(prod.Items.GetAt(i).Name)=1 }
    if '$data(have("Humidity Ingest Process")) {
        set item=##class(Ens.Config.Item).%New()
        set item.Name="Humidity Ingest Process",item.ClassName="HolidayPromise.Interop.HumidityIngestProcess",item.PoolSize=1,item.Enabled=1
        set item.Comment="Holiday Promise Check: stores humidity readings and maintains the humidity issue"
        do prod.Items.Insert(item) set changed=1
    }
    if '$data(have("Humidity File Service")) {
        set item=##class(Ens.Config.Item).%New()
        set item.Name="Humidity File Service",item.ClassName="HolidayPromise.Interop.HumidityFileService",item.PoolSize=1,item.Enabled=1
        set item.Comment="Holiday Promise Check: picks up humidity readings files from the external collector"
        do ..AddSetting(item,"Adapter","FilePath",..#HUMIDITYDIR_"/in/")
        do ..AddSetting(item,"Adapter","FileSpec","*.json")
        do ..AddSetting(item,"Adapter","ArchivePath",..#HUMIDITYDIR_"/archive/")
        do ..AddSetting(item,"Adapter","WorkPath",..#HUMIDITYDIR_"/work/")
        do ..AddSetting(item,"Adapter","CallInterval","2")
        do ..AddSetting(item,"Host","TargetConfigName","Humidity Ingest Process")
        do prod.Items.Insert(item) set changed=1
    }
    if changed {
        set sc=prod.%Save() quit:$$$ISERR(sc) sc
        set sc=##class(Ens.Config.Production).SaveToClass(prod) quit:$$$ISERR(sc) sc
        set sc=$system.OBJ.Compile(prodName,"ck-d") quit:$$$ISERR(sc) sc
    }
    // Always reconcile the running production with its definition: the new hosts only start on an update.
    if state=1,##class(Ens.Director).ProductionNeedsUpdate(.reason) {
        set sc=##class(Ens.Director).UpdateProduction(60)
        write "production updated: ",$select($$$ISOK(sc):"OK",1:$system.Status.GetErrorText(sc)),!
    }
    quit sc
}

ClassMethod AddSetting(item As Ens.Config.Item, target As %String, name As %String, value As %String)
{
    set s=##class(Ens.Config.Setting).%New()
    set s.Target=target,s.Name=name,s.Value=value
    do item.Settings.Insert(s)
}

}
