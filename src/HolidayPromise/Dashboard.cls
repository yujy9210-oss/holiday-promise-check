/// SQL-backed figures of the one-screen dashboard (cards that have no SCO KPI behind them).
/// Every block names its source table and rule so the page can label the card.
Class HolidayPromise.Dashboard Extends %RegisteredObject
{

/// asOf: snapshot date YYYY-MM-DD (default: the data snapshot date used by the lot API).
ClassMethod Summary(asOf As %String = "", Output result As %DynamicObject, Output httpStatus As %String) As %Status
{
    set httpStatus="200 OK",result={}
    if asOf="" { set asOf=##class(HolidayPromise.Lots).#SNAPSHOTDATE }
    if (asOf'?4N1"-"2N1"-"2N)||($zdateh(asOf,3,,,,,,,"")="") { set httpStatus="400 Bad Request",result={"error":"asOf must be YYYY-MM-DD"} quit $$$OK }
    set minDays=##class(HolidayPromise.Lots).#MINDAYS
    set result.asOf=asOf

    // ---- late orders: sales orders that are not closed and whose committed ship date is before asOf
    set late={"rule":"orderStatus <> Closed AND committedShipDate < asOf","source":"SQL on SC_Data.SalesOrder","byStatus":{}}
    set (total,notFull)=0
    set rs=##class(%SQL.Statement).%ExecDirect(,"SELECT %EXACT(orderStatus) AS st, COUNT(*) AS n, SUM(orderValue) AS val FROM SC_Data.SalesOrder WHERE UPPER(orderStatus)<>'CLOSED' AND committedShipDate < TO_DATE(?,'YYYY-MM-DD') GROUP BY %EXACT(orderStatus)",asOf)
    while rs.%Next() {
        do late.byStatus.%Set(rs.%Get("st"),+rs.%Get("n"),"number")
        set total=total+rs.%Get("n")
        if $zconvert(rs.%Get("st"),"U")'="FULLSHIP" { set notFull=notFull+rs.%Get("n") }
    }
    do late.%Set("total",total,"number"),late.%Set("notShippedInFull",notFull,"number")
    set rs=##class(%SQL.Statement).%ExecDirect(,"SELECT COUNT(*) AS n FROM SC_Data.SalesOrder WHERE UPPER(orderStatus)<>'CLOSED'")
    do rs.%Next() do late.%Set("unclosedOrders",+rs.%Get("n"),"number")
    set result.lateOrders=late

    // ---- revenue of closed sales orders
    set rev={"rule":"SUM(orderValue) of sales orders with orderStatus = Closed","source":"SQL on SC_Data.SalesOrder"}
    set rs=##class(%SQL.Statement).%ExecDirect(,"SELECT COUNT(*) AS n, SUM(orderValue) AS val, MIN(%EXACT(orderCurrency)) AS c1, MAX(%EXACT(orderCurrency)) AS c2 FROM SC_Data.SalesOrder WHERE UPPER(orderStatus)='CLOSED'")
    do rs.%Next()
    do rev.%Set("orders",+rs.%Get("n"),"number"),rev.%Set("value",+rs.%Get("val"),"number")
    set rev.currency=$select(rs.%Get("c1")=rs.%Get("c2"):rs.%Get("c1"),1:"mixed")
    set rs=##class(%SQL.Statement).%ExecDirect(,"SELECT SUM(l.value) AS val FROM SC_Data.SalesOrderLine l JOIN SC_Data.SalesOrder o ON o.uid=l.salesOrderId WHERE UPPER(o.orderStatus)='CLOSED'")
    do rs.%Next() do rev.%Set("lineValue",+rs.%Get("val"),"number")
    set result.closedRevenue=rev

    // ---- inventory lots in three expiry bands (same day counting as the lot API)
    set exp={"rule":("calendar days from asOf to expirationDate: expired < 0; expiring soon 0.."_minDays_" (both ends); good > "_minDays),"source":"SQL on SC_Data.ProductInventory","bands":[]}
    do exp.%Set("minDays",+minDays,"number")
    for band="expired","expiringSoon","good","noExpirationDate" { set lots(band)=0,qty(band)=0,avail(band)=0 }
    set rs=##class(%SQL.Statement).%ExecDirect(,"SELECT DATEDIFF('dd',TO_DATE(?,'YYYY-MM-DD'),expirationDate) AS days, quantity, quantityReserved FROM SC_Data.ProductInventory",asOf)
    while rs.%Next() {
        set days=rs.%Get("days")
        set band=$select(days="":"noExpirationDate",days<0:"expired",days'>minDays:"expiringSoon",1:"good")
        set lots(band)=lots(band)+1,qty(band)=qty(band)+rs.%Get("quantity")
        set a=rs.%Get("quantity")-rs.%Get("quantityReserved")
        if a>0 { set avail(band)=avail(band)+a }
    }
    for band="expired","expiringSoon","good","noExpirationDate" {
        continue:(band="noExpirationDate")&&(lots(band)=0)
        set b={"band":(band)}
        do b.%Set("lots",lots(band),"number"),b.%Set("quantity",qty(band),"number"),b.%Set("available",avail(band),"number")
        do exp.bands.%Push(b)
    }
    set result.expiry=exp

    // ---- items that have inventory lots (for the lot lookup)
    set result.items=[]
    set rs=##class(%SQL.Statement).%ExecDirect(,"SELECT DISTINCT %EXACT(i.productId) AS id, p.name AS name FROM SC_Data.ProductInventory i LEFT JOIN SC_Data.Product p ON p.uid=i.productId ORDER BY 1")
    while rs.%Next() { do result.items.%Push({"id":(rs.%Get("id")),"name":(rs.%Get("name"))}) }
    quit $$$OK
}

/// Hourly humidity series of a location for the dashboard chart: the last `hours` past hours plus the forecast.
ClassMethod HumiditySeries(locationId As %String, hours As %Integer = 168, Output result As %DynamicObject) As %Status
{
    set result={"locationId":(locationId),"source":"SQL on HolidayPromise_Data.HumidityReading","points":[]}
    set last=""
    &sql(SELECT MAX(observedAt) INTO :last FROM HolidayPromise_Data.HumidityReading WHERE locationId=:locationId AND kind='hourly')
    quit:last="" $$$OK
    set from=$system.SQL.Functions.DATEADD("hh",-hours,last)
    set rs=##class(%SQL.Statement).%ExecDirect(,"SELECT observedAt, %EXACT(kind) AS kind, relativeHumidity FROM HolidayPromise_Data.HumidityReading WHERE locationId=? AND ((kind='hourly' AND observedAt>?) OR (kind='forecast' AND observedAt>?)) ORDER BY observedAt, kind DESC",locationId,from,last)
    while rs.%Next() {
        set p={"t":($translate(rs.%Get("observedAt")," ","T")_"Z"),"kind":(rs.%Get("kind"))}
        do p.%Set("rh",+rs.%Get("relativeHumidity"),"number")
        do result.points.%Push(p)
    }
    quit $$$OK
}

}
