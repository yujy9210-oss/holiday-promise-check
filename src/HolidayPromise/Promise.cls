/// Promise Check: can the open sales orders be shipped from the stock on hand?
///
/// Rules (version 1, all stated in the API output):
///  - Demand: sales orders with orderStatus = Open only. Each order line is a finished product; it is
///    exploded one level through SC_Data.BOM into parts (line quantity x BOM quantity).
///  - Supply: the lots in SC_Data.ProductInventory, shared by all orders. A lot can serve an order when it
///    still has more than minDays calendar days left on the order's ship date
///    (ship date = committedShipDate, or asOf when that date is already past). Available quantity of a
///    lot = quantity - quantityReserved.
///  - Allocation: orders are served in the order of committedShipDate, then orderPlacedDate, then uid.
///    An order is "promisable" when every part it needs can be covered; it then takes the stock, earliest
///    expiring usable lot first. Otherwise it is "short", takes nothing, and the next order is tried.
///  - Not considered in the allocation: inbound supply, assembly capacity, orders that are
///    PartialShip / FullShip / Closed.
///  - Inbound supply is shown as evidence only (shipments in transit with their ETA, open purchase orders
///    with their requested delivery date). It is not allocated: an inbound lot has no expiration date yet,
///    so the shelf-life rule cannot be applied to it.
///  - The result is the outcome of this priority rule, not the largest number of orders that could be
///    shipped: serving the orders in another sequence can cover more (or fewer) of them.
Class HolidayPromise.Promise Extends %RegisteredObject
{

/// Run the allocation. st is a local array:
///   st("n")                       number of open orders
///   st("order",i)                 $lb(uid, customerId, committedShipDate, shipDay, orderValue, status, orderPlacedDate)
///   st("idx",uid)                 i
///   st("need",i,part)             quantity needed
///   st("avail",i,part)            quantity usable for this order when its turn came
///   st("alloc",i,part,expDay,lot) quantity taken from the lot
///   st("lot",part,expDay,lot)     remaining quantity;  st("lot0",...) the same before the run
ClassMethod Run(asOf As %String, minDays As %Integer, Output st) As %Status
{
    kill st
    set asOfDay=$zdateh(asOf,3)
    set rs=##class(%SQL.Statement).%ExecDirect(,"SELECT %EXACT(uid) AS uid, %EXACT(productId) AS part, expirationDate, quantity, quantityReserved FROM SC_Data.ProductInventory")
    while rs.%Next() {
        set avail=rs.%Get("quantity")-rs.%Get("quantityReserved")
        continue:avail'>0
        continue:rs.%Get("expirationDate")=""
        set expDay=+$zdatetimeh(rs.%Get("expirationDate"),3)
        set st("lot",rs.%Get("part"),expDay,rs.%Get("uid"))=avail
    }
    merge st("lot0")=st("lot")
    set rs=##class(%SQL.Statement).%ExecDirect(,"SELECT %EXACT(uid) AS uid, %EXACT(customerId) AS customerId, committedShipDate, orderPlacedDate, orderValue FROM SC_Data.SalesOrder WHERE UPPER(orderStatus)='OPEN' ORDER BY committedShipDate, orderPlacedDate, %EXACT(uid)")
    set n=0
    while rs.%Next() {
        set n=n+1,ship=rs.%Get("committedShipDate")
        set shipDay=$select(ship="":asOfDay,1:+$zdatetimeh(ship,3))
        if shipDay<asOfDay { set shipDay=asOfDay }
        set st("order",n)=$listbuild(rs.%Get("uid"),rs.%Get("customerId"),$extract(ship,1,10),shipDay,+rs.%Get("orderValue"),"",$extract(rs.%Get("orderPlacedDate"),1,10))
        set st("idx",rs.%Get("uid"))=n
    }
    set st("n")=n
    // needs per order and part; a product without a bill of materials is recorded under part ""
    set rs=##class(%SQL.Statement).%ExecDirect(,"SELECT %EXACT(l.salesOrderId) AS ord, %EXACT(l.productId) AS product, %EXACT(b.itemId) AS part, l.quantity AS lq, b.quantity AS bq FROM SC_Data.SalesOrderLine l JOIN SC_Data.SalesOrder o ON o.uid=l.salesOrderId LEFT JOIN SC_Data.BOM b ON b.productId=l.productId WHERE UPPER(o.orderStatus)='OPEN'")
    while rs.%Next() {
        set i=$get(st("idx",rs.%Get("ord"))) continue:i=""
        if rs.%Get("part")="" { set st("nobom",i,rs.%Get("product"))=1 continue }
        set st("need",i,rs.%Get("part"))=$get(st("need",i,rs.%Get("part")))+(rs.%Get("lq")*rs.%Get("bq"))
    }
    for i=1:1:n {
        set shipDay=$list(st("order",i),4),ok='$data(st("nobom",i))
        set part=""
        for  {
            set part=$order(st("need",i,part),1,need) quit:part=""
            set avail=0,expDay=shipDay+minDays
            for  { set expDay=$order(st("lot",part,expDay)) quit:expDay=""  set lot="" for  { set lot=$order(st("lot",part,expDay,lot),1,q) quit:lot=""  set avail=avail+q } }
            set st("avail",i,part)=avail
            if avail<need { set ok=0 }
        }
        set $list(st("order",i),6)=$select(ok:"promisable",1:"short")
        continue:'ok
        set part=""
        for  {
            set part=$order(st("need",i,part),1,need) quit:part=""
            set expDay=shipDay+minDays
            for  {
                set expDay=$order(st("lot",part,expDay)) quit:expDay=""
                set lot=""
                for  {
                    set lot=$order(st("lot",part,expDay,lot),1,q) quit:lot=""
                    continue:q'>0
                    set take=$select(q<need:q,1:need)
                    set st("lot",part,expDay,lot)=q-take,st("alloc",i,part,expDay,lot)=take,need=need-take
                    quit:need=0
                }
                quit:need=0
            }
        }
    }
    quit $$$OK
}

/// Inbound supply per part, for evidence:
///   inb(part,"transit")        $lb(shipments, quantity, earliest ETA, latest ETA)   shipments without an actual arrival
///   inb(part,"transit",etaDay) quantity with that ETA day
/// (dates are compared as strings with the sorts-after operator: < and > would compare them as numbers)
///   inb(part,"po")             $lb(lines, quantity, earliest, latest requested delivery date)   purchase orders with status Open
ClassMethod Inbound(Output inb)
{
    kill inb
    set rs=##class(%SQL.Statement).%ExecDirect(,"SELECT %EXACT(l.productId) AS part, l.quantityShipped AS q, s.estimatedTimeOfArrival AS eta FROM SC_Data.SupplyShipmentLine l JOIN SC_Data.SupplyShipment s ON s.uid=l.supplyShipmentId WHERE s.actualTimeOfArrival IS NULL")
    while rs.%Next() {
        set part=rs.%Get("part"),eta=$extract(rs.%Get("eta"),1,10),cur=$get(inb(part,"transit"),$listbuild(0,0,"",""))
        set $list(cur,1)=$list(cur,1)+1,$list(cur,2)=$list(cur,2)+rs.%Get("q")
        if eta'="" {
            if ($list(cur,3)="")||($list(cur,3)]]eta) { set $list(cur,3)=eta }
            if ($list(cur,4)="")||(eta]]$list(cur,4)) { set $list(cur,4)=eta }
            set day=$zdateh(eta,3),inb(part,"transit",day)=$get(inb(part,"transit",day))+rs.%Get("q")
        }
        set inb(part,"transit")=cur
    }
    set rs=##class(%SQL.Statement).%ExecDirect(,"SELECT %EXACT(l.productId) AS part, l.quantity AS q, o.requestedDeliveryDate AS d FROM SC_Data.PurchaseOrderLine l JOIN SC_Data.PurchaseOrder o ON o.uid=l.purchaseOrderId WHERE UPPER(o.orderStatus)='OPEN'")
    while rs.%Next() {
        set part=rs.%Get("part"),d=$extract(rs.%Get("d"),1,10),cur=$get(inb(part,"po"),$listbuild(0,0,"",""))
        set $list(cur,1)=$list(cur,1)+1,$list(cur,2)=$list(cur,2)+rs.%Get("q")
        if d'="" {
            if ($list(cur,3)="")||($list(cur,3)]]d) { set $list(cur,3)=d }
            if ($list(cur,4)="")||(d]]$list(cur,4)) { set $list(cur,4)=d }
        }
        set inb(part,"po")=cur
    }
}

/// JSON block with the inbound evidence of one part; shipDay (optional) adds the quantity in transit due by that day.
ClassMethod InboundJson(ByRef inb, part As %String, shipDay As %Integer = "") As %DynamicObject
{
    set t=$get(inb(part,"transit"),$listbuild(0,0,"","")),po=$get(inb(part,"po"),$listbuild(0,0,"",""))
    set o={"note":"evidence only, not allocated","inTransit":{},"openPurchaseOrders":{}}
    do o.inTransit.%Set("shipments",$list(t,1),"number"),o.inTransit.%Set("quantity",$list(t,2),"number")
    set o.inTransit.earliestEta=$list(t,3),o.inTransit.latestEta=$list(t,4)
    if shipDay'="" {
        set q=0,day=""
        for  { set day=$order(inb(part,"transit",day),1,x) quit:day=""  quit:day>shipDay  set q=q+x }
        do o.inTransit.%Set("quantityDueByShipDate",q,"number")
    }
    do o.openPurchaseOrders.%Set("lines",$list(po,1),"number"),o.openPurchaseOrders.%Set("quantity",$list(po,2),"number")
    set o.openPurchaseOrders.earliestRequestedDelivery=$list(po,3),o.openPurchaseOrders.latestRequestedDelivery=$list(po,4)
    quit o
}

ClassMethod Params(ByRef asOf As %String, ByRef minDays As %String, Output result As %DynamicObject, Output httpStatus As %String) As %Boolean
{
    set httpStatus="200 OK",result={}
    if asOf="" { set asOf=##class(HolidayPromise.Lots).#SNAPSHOTDATE }
    if minDays="" { set minDays=##class(HolidayPromise.Lots).#MINDAYS }
    if (asOf'?4N1"-"2N1"-"2N)||($zdateh(asOf,3,,,,,,,"")="") { set httpStatus="400 Bad Request",result={"error":"asOf must be YYYY-MM-DD"} quit 0 }
    if (minDays'?1.3N) { set httpStatus="400 Bad Request",result={"error":"minDays must be a whole number 0..999"} quit 0 }
    set result.asOf=asOf
    do result.%Set("minDays",+minDays,"number")
    set result.rules=["only sales orders with orderStatus Open","order lines exploded one level through the bill of materials","a lot is usable when more than minDays calendar days remain on the ship date (committedShipDate, or asOf if already past)","orders served by committedShipDate, orderPlacedDate, uid; all parts or nothing; earliest expiring usable lot first","inbound supply and assembly capacity are not allocated; inbound supply is listed as evidence only","this is the outcome of the priority rule, not the largest number of orders that could be shipped"]
    quit 1
}

/// GET /promise/summary
ClassMethod Summary(asOf As %String = "", minDays As %String = "", Output result As %DynamicObject, Output httpStatus As %String) As %Status
{
    quit:'..Params(.asOf,.minDays,.result,.httpStatus) $$$OK
    do ..Run(asOf,minDays,.st)
    do ..Inbound(.inb)
    set (nOk,nShort,vOk,vShort)=0,firstShort="",shortList=[]
    for i=1:1:st("n") {
        set o=st("order",i)
        if $list(o,6)="promisable" { set nOk=nOk+1,vOk=vOk+$list(o,5) continue }
        set nShort=nShort+1,vShort=vShort+$list(o,5)
        set row={"order":($list(o,1)),"customerId":($list(o,2)),"committedShipDate":($list(o,3)),"shortParts":[]}
        do row.%Set("queuePosition",i,"number"),row.%Set("orderValue",$list(o,5),"number")
        set part=""
        for  { set part=$order(st("need",i,part),1,need) quit:part=""  if st("avail",i,part)<need { do row.shortParts.%Push(part) set partShort(part)=$get(partShort(part))+1 } }
        do shortList.%Push(row)
    }
    set result.orders={}
    do result.orders.%Set("open",st("n"),"number"),result.orders.%Set("promisable",nOk,"number"),result.orders.%Set("short",nShort,"number")
    set result.orderValue={}
    do result.orderValue.%Set("promisable",vOk,"number"),result.orderValue.%Set("short",vShort,"number")
    set result.parts=[]
    set part=""
    for  {
        set part=$order(st("lot0",part)) quit:part=""
        set (onHand,left,demand,alloc)=0
        set e="" for  { set e=$order(st("lot0",part,e)) quit:e=""  set l="" for  { set l=$order(st("lot0",part,e,l),1,q) quit:l=""  set onHand=onHand+q,left=left+st("lot",part,e,l) } }
        for i=1:1:st("n") { set demand=demand+$get(st("need",i,part)) }
        set p={"partId":(part)}
        do p.%Set("available",onHand,"number"),p.%Set("demandOpenOrders",demand,"number"),p.%Set("allocated",onHand-left,"number"),p.%Set("remaining",left,"number"),p.%Set("shortOrders",+$get(partShort(part)),"number")
        set p.inbound=..InboundJson(.inb,part)
        do result.parts.%Push(p)
    }
    set result.shortOrders=shortList
    quit $$$OK
}

/// GET /promise/check?order=uid
ClassMethod Check(order As %String, asOf As %String = "", minDays As %String = "", Output result As %DynamicObject, Output httpStatus As %String) As %Status
{
    quit:'..Params(.asOf,.minDays,.result,.httpStatus) $$$OK
    if order="" { set httpStatus="400 Bad Request",result={"error":"order is required"} quit $$$OK }
    set (uid,status,cust,ship,val)=""
    &sql(SELECT %EXACT(uid), %EXACT(orderStatus), %EXACT(customerId), committedShipDate, orderValue INTO :uid, :status, :cust, :ship, :val FROM SC_Data.SalesOrder WHERE uid=:order)
    if SQLCODE'=0 { set httpStatus="404 Not Found",result={"error":("unknown sales order '"_order_"'")} quit $$$OK }
    set result.order={"uid":(uid),"orderStatus":(status),"customerId":(cust),"committedShipDate":($extract(ship,1,10))}
    do result.order.%Set("orderValue",+val,"number")
    if $zconvert(status,"U")'="OPEN" { set result.status="notChecked",result.reason="only Open sales orders are checked" quit $$$OK }
    do ..Run(asOf,minDays,.st)
    do ..Inbound(.inb)
    set i=st("idx",uid),o=st("order",i)
    set result.status=$list(o,6),result.shipDateUsed=$zdate($list(o,4),3)
    do result.%Set("queuePosition",i,"number"),result.%Set("openOrders",st("n"),"number")
    set result.lines=[]
    set rs=##class(%SQL.Statement).%ExecDirect(,"SELECT %EXACT(productId) AS p, quantity FROM SC_Data.SalesOrderLine WHERE salesOrderId=? ORDER BY lineNumber",uid)
    while rs.%Next() { set l={"productId":(rs.%Get("p"))} do l.%Set("quantity",+rs.%Get("quantity"),"number") do result.lines.%Push(l) }
    set result.parts=[]
    set part=""
    for  {
        set part=$order(st("need",i,part),1,need) quit:part=""
        set p={"partId":(part),"lots":[]}
        do p.%Set("need",need,"number"),p.%Set("usableWhenChecked",st("avail",i,part),"number"),p.%Set("short",$select(st("avail",i,part)<need:need-st("avail",i,part),1:0),"number")
        set e=""
        for  { set e=$order(st("alloc",i,part,e)) quit:e=""  set l="" for  { set l=$order(st("alloc",i,part,e,l),1,q) quit:l=""
            set a={"lotId":(l),"expirationDate":($zdate(e,3))} do a.%Set("quantity",q,"number") do p.lots.%Push(a) } }
        if st("avail",i,part)<need { set p.inbound=..InboundJson(.inb,part,$list(o,4)) }
        do result.parts.%Push(p)
    }
    if $data(st("nobom",i)) { set result.reason="a product on the order has no bill of materials" }
    quit $$$OK
}

}
