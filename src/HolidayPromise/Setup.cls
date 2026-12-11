/// One-time setup for the Holiday Promise Check tool. Run from the SC namespace:
///   do ##class(HolidayPromise.Setup).Run()
Class HolidayPromise.Setup Extends %RegisteredObject
{

Parameter WEBAPP = "/api/holiday";

ClassMethod Run() As %Status
{
    set sc=..WebApp()
    write "web application ",..#WEBAPP,": ",$select($$$ISOK(sc):"OK",1:$system.Status.GetErrorText(sc)),!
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

}
