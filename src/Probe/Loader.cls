/// Probe-only CSV loader for the official CrunchCo contest dataset -> SC_Data tables.
/// map: "csvHeader=column;csvHeader=column;..." ; column "-" means: not loaded (no matching SC_Data column).
Class Probe.Loader Extends %RegisteredObject
{

/// Split one CSV record (RFC4180 quoting) into fields(1..n)
ClassMethod Split(line As %String, Output fields) As %Integer
{
    kill fields set n=1,fields(1)="",inq=0,len=$length(line)
    for i=1:1:len {
        set ch=$extract(line,i)
        if inq {
            if ch="""" { if $extract(line,i+1)="""" { set fields(n)=fields(n)_"""",i=i+1 } else { set inq=0 } }
            else { set fields(n)=fields(n)_ch }
        } else {
            if ch="""" { set inq=1 }
            elseif ch="," { set n=n+1,fields(n)="" }
            else { set fields(n)=fields(n)_ch }
        }
    }
    quit n
}

ClassMethod LoadCsv(file As %String, table As %String, map As %String) As %Status
{
    set sc=$$$OK
    // idempotent: never load into a table that already has rows
    set c0=##class(%SQL.Statement).%ExecDirect(,"SELECT COUNT(*) FROM SC_Data."_table) do c0.%Next()
    if c0.%GetData(1)>0 { write table,": SKIPPED, table already has ",c0.%GetData(1)," rows",! quit $$$OK }
    for i=1:1:$length(map,";") { set p=$piece(map,";",i) continue:p=""  set m($zconvert($piece(p,"=",1),"L"))=$piece(p,"=",2) }
    // column types
    set rs=##class(%SQL.Statement).%ExecDirect(,"SELECT COLUMN_NAME,DATA_TYPE FROM INFORMATION_SCHEMA.COLUMNS WHERE TABLE_SCHEMA='SC_Data' AND TABLE_NAME=?",table)
    while rs.%Next() { set type(rs.%GetData(1))=rs.%GetData(2) }
    set stream=##class(%Stream.FileCharacter).%New()
    set stream.TranslateTable="UTF8"
    set sc=stream.LinkToFile(file) quit:$$$ISERR(sc) sc
    set hdr=$translate(stream.ReadLine(),$char(13,65279))
    set nh=..Split(hdr,.h)
    set cols="",qs="",nc=0
    for i=1:1:nh {
        set key=$zconvert(h(i),"L")
        if '$data(m(key)) { write "  !! header not in map: ",h(i),! set pos(i)="" continue }
        if m(key)="-" { write "  (skipped header: ",h(i),")",! set pos(i)="" continue }
        if '$data(type(m(key))) { write "  !! no such column: ",m(key),! set pos(i)="" continue }
        set nc=nc+1,pos(i)=m(key),cols=cols_$select(nc>1:",",1:"")_m(key),qs=qs_$select(nc>1:",",1:"")_"?"
    }
    set st=##class(%SQL.Statement).%New(1)  // ODBC select mode
    set sc=st.%Prepare("INSERT INTO SC_Data."_table_" ("_cols_") VALUES ("_qs_")") quit:$$$ISERR(sc) sc
    set (read,ok,err)=0
    while 'stream.AtEnd {
        set line=$translate(stream.ReadLine(),$char(13))
        continue:line=""
        set read=read+1
        set nf=..Split(line,.f)
        kill args set k=0
        for i=1:1:nh {
            continue:pos(i)=""
            set v=$get(f(i)),t=type(pos(i))
            if t="timestamp",v?4N1"-"2N1"-"2N { set v=v_" 00:00:00" }
            if t="bit" { set u=$zconvert(v,"U"),v=$select(u="YES":1,u="TRUE":1,u="1":1,u="":"",1:0) }
            set k=k+1,args(k)=v
        }
        set args=k
        set r=st.%Execute(args...)
        if r.%SQLCODE=0 { set ok=ok+1 }
        else { set err=err+1 if err<4 { write "  !! row ",read," SQLCODE=",r.%SQLCODE," ",r.%Message,! } }
    }
    set c=##class(%SQL.Statement).%ExecDirect(,"SELECT COUNT(*) FROM SC_Data."_table) do c.%Next()
    write table,": csv_data_rows=",read," inserted=",ok," errors=",err," table_count=",c.%GetData(1),!
    quit $$$OK
}

ClassMethod LoadAll(dir As %String) As %Status
{
    set d=dir
    do ..LoadCsv(d_"locations.csv","Location","ID=uid;Name=name;Type=type;Status=status;Street=street;City=city;State=stateProvince;Country=country;Zip=postalCode;Coordinates=coordinates")
    do ..LoadCsv(d_"carriers.csv","Carrier","ID=uid;Name=name;Type=type;Status=status")
    do ..LoadCsv(d_"suppliers.csv","Supplier","ID=uid;Name=name;Type=type;Status=status;PrimaryLocation=primaryLocationId")
    do ..LoadCsv(d_"customers.csv","Customer","ID=uid;Name=name;Type=type;Status=status;PrimaryLocation=primaryLocationId")
    do ..LoadCsv(d_"products.csv","Product","ID=uid;Name=name;Type=type;Brand=productBrand;Category=productCategory;Family=productFamily;ImageUrl=-")
    do ..LoadCsv(d_"BOM.csv","BOM","bomid=uid;ProductId=productId;ItemId=itemId;Parent Item Id=parentItemId;Quantity=quantity;Unit of Measure=unitOfMeasure;Is Alternate=isAlternate;SubstituteFor=substituteFor")
    do ..LoadCsv(d_"demandPlan.csv","DemandPlan","ID=uid;Product=productId;Location=locationId;StartDate=startDate;PeriodLength=timeFrameDays;Quantity=quantity;QuantityUOM=quantityUom")
    do ..LoadCsv(d_"inventoryThresholds.csv","InventoryThreshold","id=uid;LocationId=siteLocationId;ProductId=productId;UpperThreshold=quantityUpperThreshold;LowerThreshold=quantityLowerThreshold")
    do ..LoadCsv(d_"productInventory.csv","ProductInventory","id=uid;LocationId=siteLocationId;ProductId=productId;Quantity=quantity;UoM=quantityUom;ExpirationDate=expirationDate")
    do ..LoadCsv(d_"purchaseOrders.csv","PurchaseOrder","ID=uid;SupplierId=supplierId;Status=orderStatus;PlacedDate=orderPlacedDate;ShipTo=shipToLocationId;OrderValue=orderValue;ValueCurrency=orderCurrency;RequestShipDate=requestedShipDate;RequestedDeliveryDate=requestedDeliveryDate")
    do ..LoadCsv(d_"purchaseOrderLines.csv","PurchaseOrderLine","ID=uid;OrderId=purchaseOrderId;lineNumber=lineNumber;ProductId=productId;Quantity=quantity;UoM=unitOfMeasure;Status=status;Value=value;Currency=valueCurrency")
    do ..LoadCsv(d_"salesOrders.csv","SalesOrder","ID=uid;CustomerId=customerId;Status=orderStatus;Type=-;PlacedDate=orderPlacedDate;ShipTo=shipToLocationId;OrderValue=orderValue;ValueCurrency=orderCurrency;RequestShipDate=requestedShipDate;RequestedDeliveryDate=requestedDeliveryDate;CommittedShipDate=committedShipDate;CommittedDeliveryDate=committedDeliveryDate")
    do ..LoadCsv(d_"salesOrderLines.csv","SalesOrderLine","ID=uid;OrderId=salesOrderId;lineNumber=lineNumber;ProductId=productId;Quantity=quantity;UoM=unitOfMeasure;Status=status;Value=value;Currency=valueCurrency")
    set shp="Status=status;CarrierID=carrierId;OriginId=originLocationId;DestinationId=destinationLocationId;ShipDate=actualShipDate;ETA=estimatedTimeOfArrival;DeliveryDate=actualTimeOfArrival;RequestedDeliveryDate=requestedTimeOfArrival;CommittedDeliveryDate=committedTimeOfArrival;TransportMode=transportMode;LatestCoordinate=latestCoordinate"
    do ..LoadCsv(d_"supplyShipments.csv","SupplyShipment","ID=uid;SupplierId=supplierId;"_shp)
    do ..LoadCsv(d_"supplyShipmentLines.csv","SupplyShipmentLine","ID=uid;ShipmentId=supplyShipmentId;lineNumber=lineNumber;OrderLineId=purchaseOrderLineId;OrderId=purchaseOrderId;OrderLineNumber=purchaseOrderLineNumber;ProductId=productId;Quantity=quantityShipped;UoM=unitOfMeasure")
    do ..LoadCsv(d_"salesShipments.csv","SalesShipment","ID=uid;CustomerId=customerId;"_shp)
    do ..LoadCsv(d_"salesShipmentLines.csv","SalesShipmentLine","ID=uid;ShipmentId=salesShipmentId;lineNumber=lineNumber;OrderLineId=salesOrderLineId;OrderId=salesOrderId;OrderLineNumber=salesOrderLineNumber;ProductId=productId;Quantity=quantityShipped;UoM=unitOfMeasure")
    quit $$$OK
}

}
