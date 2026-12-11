/// IRIS BI cube over the SCO locations (one fact per SC_Data.Location row) with the latest humidity
/// evaluation of each location. Its source is the SCO Location object, so SCO Business KPIs built on it
/// can list locations and raise issues against them (base object "Location").
/// Location rows do not change when the humidity changes, so HolidayPromise.Humidity rebuilds this cube
/// after every evaluation (it has one fact per location).
Class HolidayPromise.Analytics.LocationHumidityCube Extends %DeepSee.CubeDefinition [ DependsOn = (SC.Data.Location, HolidayPromise.Data.HumidityStatus), ProcedureBlock ]
{

XData Cube [ XMLNamespace = "http://www.intersystems.com/deepsee" ]
{
<cube xmlns="http://www.intersystems.com/deepsee" name="LocationHumidityCube" displayName="LocationHumidityCube" description="Latest sustained-humidity evaluation per location" sourceClass="SC.Data.Location" countMeasureName="%COUNT" defaultListing="LocationHumidityListing">
  <dimension name="location" hasAll="false" type="data">
    <hierarchy name="H1">
      <level name="locationId" displayName="Location" sourceProperty="uid" nullReplacement="Unknown"/>
    </hierarchy>
  </dimension>
  <dimension name="locationType" hasAll="false" type="data">
    <hierarchy name="H1">
      <level name="type" displayName="Location type" sourceProperty="type" nullReplacement="Unknown"/>
    </hierarchy>
  </dimension>
  <dimension name="humidityState" hasAll="false" type="data">
    <hierarchy name="H1">
      <level name="state" displayName="Humidity state" sourceExpression="##class(HolidayPromise.Analytics.LocationHumidityCube).Status(%source.uid,&quot;state&quot;)" nullReplacement="NotMonitored"/>
    </hierarchy>
  </dimension>
  <dimension name="humidityPhase" hasAll="false" type="data">
    <hierarchy name="H1">
      <level name="phase" displayName="Phase" sourceExpression="##class(HolidayPromise.Analytics.LocationHumidityCube).Status(%source.uid,&quot;phase&quot;)" nullReplacement="NotMonitored"/>
    </hierarchy>
  </dimension>
  <measure name="currentHumidity" displayName="Current relative humidity" sourceExpression="##class(HolidayPromise.Analytics.LocationHumidityCube).Status(%source.uid,&quot;currentHumidity&quot;)" aggregate="MAX" type="number"/>
  <measure name="currentRunHours" displayName="Current run hours" sourceExpression="##class(HolidayPromise.Analytics.LocationHumidityCube).Status(%source.uid,&quot;currentRunHours&quot;)" aggregate="MAX" type="number"/>
  <measure name="sustainedHours" displayName="Sustained hours" sourceExpression="##class(HolidayPromise.Analytics.LocationHumidityCube).Status(%source.uid,&quot;sustainedHours&quot;)" aggregate="MAX" type="number"/>
  <listing name="LocationHumidityListing" fieldList="uid,name,type,city,stateProvince" orderBy="uid"/>
</cube>
}

/// One property of the latest humidity evaluation of a location; "" when the location is not monitored.
ClassMethod Status(locationUid As %String, property As %String) As %String
{
    if locationUid="" quit ""
    set st=##class(HolidayPromise.Data.HumidityStatus).LocationKeyOpen(locationUid)
    if '$isobject(st) quit ""
    quit $property(st,property)
}

Parameter DOMAIN;

}
