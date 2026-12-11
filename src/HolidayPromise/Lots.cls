/// Next-expiring lot logic (contest task 2).
/// A lot is one row of SC_Data.ProductInventory (the contest dataset has no lotNumber, so the row uid is the lot id).
/// A lot is eligible when it has stock and its expiration DATE is more than minDays days after the as-of date.
/// Days are counted on calendar dates (time of day ignored):
///   days < 0            expired
///   0 <= days <= minDays expiring too soon to ship (the as-of day and day minDays are both excluded)
///   days > minDays       eligible
Class HolidayPromise.Lots Extends %RegisteredObject
{

/// Snapshot date of the contest dataset; used when asOf is not given.
Parameter SNAPSHOTDATE = "2026-12-11";

/// "Too soon to ship" window in days (3 weeks).
Parameter MINDAYS = 21;

ClassMethod Next(item As %String, asOf As %String = "", minDays As %String = "", Output result As %DynamicObject, Output httpStatus As %String) As %Status
{
    set result={},httpStatus="200 OK"
    if asOf="" { set asOf=..#SNAPSHOTDATE }
    if minDays="" { set minDays=..#MINDAYS }
    if item="" { quit ..Fail(.result,.httpStatus,"400 Bad Request","query parameter 'item' is required") }
    if asOf'?4N1"-"2N1"-"2N { quit ..Fail(.result,.httpStatus,"400 Bad Request","asOf must be YYYY-MM-DD") }
    set asOfH=$zdateh(asOf,3,,,,,,,"")
    if asOfH="" { quit ..Fail(.result,.httpStatus,"400 Bad Request","asOf is not a valid date") }
    if (minDays'?1.4N) { quit ..Fail(.result,.httpStatus,"400 Bad Request","minDays must be a non-negative integer") }
    set minDays=+minDays

    set st=##class(%SQL.Statement).%New(1)
    set rs=##class(%SQL.Statement).%ExecDirect(.st,"SELECT uid,name,type FROM SC_Data.Product WHERE uid=?",item)
    if rs.%SQLCODE<0 { quit ..Fail(.result,.httpStatus,"500 Internal Server Error",rs.%Message) }
    if 'rs.%Next() { quit ..Fail(.result,.httpStatus,"404 Not Found","unknown item '"_item_"'") }
    set result.item=rs.%Get("uid"),result.itemName=rs.%Get("name"),result.itemType=rs.%Get("type")
    set result.asOf=asOf,result.minDays=minDays
    set result.firstEligibleExpirationDate=$zdate(asOfH+minDays+1,3)

    set (total,noStock,expired,tooSoon,eligible)=0
    set lot=""
    set st=##class(%SQL.Statement).%New(1)
    set sql="SELECT uid,siteLocationId,lotNumber,quantity,quantityReserved,quantityUom,expirationDate,"
    set sql=sql_"DATEDIFF('dd',TO_DATE(?,'YYYY-MM-DD'),expirationDate) AS daysToExpiry "
    set sql=sql_"FROM SC_Data.ProductInventory WHERE productId=? ORDER BY expirationDate,uid"
    set rs=##class(%SQL.Statement).%ExecDirect(.st,sql,asOf,result.item)
    if rs.%SQLCODE<0 { quit ..Fail(.result,.httpStatus,"500 Internal Server Error",rs.%Message) }
    while rs.%Next() {
        set total=total+1
        set available=rs.%Get("quantity")-rs.%Get("quantityReserved")
        set days=rs.%Get("daysToExpiry")
        if available'>0 { set noStock=noStock+1 continue }
        if days="" { set tooSoon=tooSoon+1 continue }   // no expiration date: cannot promise shelf life
        if days<0 { set expired=expired+1 continue }
        if days'>minDays { set tooSoon=tooSoon+1 continue }
        set eligible=eligible+1
        if lot="" {
            set lot={}
            set lot.lotId=rs.%Get("uid")
            if rs.%Get("lotNumber")'="" { set lot.lotNumber=rs.%Get("lotNumber") }
            set lot.siteLocationId=rs.%Get("siteLocationId")
            do lot.%Set("availableQuantity",+available,"number")
            set lot.quantityUom=rs.%Get("quantityUom")
            set lot.expirationDate=$translate(rs.%Get("expirationDate")," ","T")_"Z"
            do lot.%Set("daysToExpiry",+days,"number")
        }
    }
    if lot="" {
        do result.%Set("lot","","null")
        set result.reason=$select(total=0:"no inventory lots for this item",1:"no lot has stock and expires more than "_minDays_" days after "_asOf)
    } else {
        set result.lot=lot
    }
    set result.lotCounts={"total":(total),"noStock":(noStock),"expired":(expired),"expiringTooSoon":(tooSoon),"eligible":(eligible)}
    quit $$$OK
}

ClassMethod Fail(ByRef result As %DynamicObject, ByRef httpStatus As %String, status As %String, message As %String) As %Status
{
    set httpStatus=status
    set result={"error":(message)}
    quit $$$OK
}

}
