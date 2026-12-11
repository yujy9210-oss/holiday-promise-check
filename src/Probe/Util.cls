/// Probe-only helper: schema dump for SC_Data tables.
Class Probe.Util Extends %RegisteredObject
{

ClassMethod Schema(tables As %String) As %Status
{
    set rs=##class(%SQL.Statement).%ExecDirect(,"SELECT TABLE_NAME FROM INFORMATION_SCHEMA.TABLES WHERE TABLE_SCHEMA='SC_Data' AND TABLE_TYPE='BASE TABLE' ORDER BY TABLE_NAME")
    write "TABLES: " while rs.%Next() { write rs.%GetData(1),"," } write !
    for i=1:1:$length(tables,",") {
        set t=$piece(tables,",",i)
        set rs=##class(%SQL.Statement).%ExecDirect(,"SELECT COLUMN_NAME,DATA_TYPE,IS_NULLABLE,IS_IDENTITY FROM INFORMATION_SCHEMA.COLUMNS WHERE TABLE_SCHEMA='SC_Data' AND TABLE_NAME=? ORDER BY ORDINAL_POSITION",t)
        set c=##class(%SQL.Statement).%ExecDirect(,"SELECT COUNT(*) FROM SC_Data."_t)
        set n="?" if c.%SQLCODE=0,c.%Next() { set n=c.%GetData(1) }
        write !,t," rows=",n,!,"  "
        while rs.%Next() { write rs.%GetData(1),":",rs.%GetData(2),$select(rs.%GetData(3)="NO":"!",1:""),$select(rs.%GetData(4)="YES":"#",1:""),", " }
        write !
    }
    quit $$$OK
}

}
