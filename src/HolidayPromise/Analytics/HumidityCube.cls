/// IRIS BI cube over the humidity readings (one fact per stored reading).
Class HolidayPromise.Analytics.HumidityCube Extends %DeepSee.CubeDefinition [ DependsOn = HolidayPromise.Data.HumidityReading, ProcedureBlock ]
{

/// The level "band" uses fixed bands for browsing; the alert rule itself is in HolidayPromise.Humidity.
XData Cube [ XMLNamespace = "http://www.intersystems.com/deepsee" ]
{
<cube xmlns="http://www.intersystems.com/deepsee" name="HumidityCube" displayName="HumidityCube" description="Humidity readings per location (external weather source)" sourceClass="HolidayPromise.Data.HumidityReading" countMeasureName="%COUNT" defaultListing="HumidityListing">
  <dimension name="location" hasAll="false" type="data">
    <hierarchy name="H1">
      <level name="locationId" displayName="Location" sourceProperty="locationId" nullReplacement="Unknown"/>
    </hierarchy>
  </dimension>
  <dimension name="kind" hasAll="false" type="data">
    <hierarchy name="H1">
      <level name="kind" displayName="Reading kind" sourceProperty="kind" nullReplacement="Unknown"/>
    </hierarchy>
  </dimension>
  <dimension name="humidityBand" hasAll="false" type="data">
    <hierarchy name="H1">
      <level name="band" displayName="Humidity band" sourceProperty="relativeHumidity" rangeExpression="(,70):Below70;[70,85):From70To85;[85,):AtOrAbove85;" nullReplacement="Unknown"/>
    </hierarchy>
  </dimension>
  <dimension name="source" hasAll="false" type="data">
    <hierarchy name="H1">
      <level name="source" displayName="Source" sourceProperty="source" nullReplacement="Unknown"/>
    </hierarchy>
  </dimension>
  <dimension name="observedAt" hasAll="false" type="time" sourceProperty="observedAt">
    <hierarchy name="H1">
      <level name="month" displayName="Month" timeFunction="MonthYear"/>
      <level name="day" displayName="Day" timeFunction="DayMonthYear"/>
    </hierarchy>
  </dimension>
  <measure name="relativeHumidityAvg" displayName="Average relative humidity" sourceProperty="relativeHumidity" aggregate="AVG" type="number"/>
  <measure name="relativeHumidityMax" displayName="Maximum relative humidity" sourceProperty="relativeHumidity" aggregate="MAX" type="number"/>
  <measure name="temperatureAvg" displayName="Average temperature C" sourceProperty="temperatureC" aggregate="AVG" type="number"/>
  <listing name="HumidityListing" fieldList="locationId,observedAt,kind,relativeHumidity,temperatureC,source" orderBy="observedAt"/>
</cube>
}

Parameter DOMAIN;

}
