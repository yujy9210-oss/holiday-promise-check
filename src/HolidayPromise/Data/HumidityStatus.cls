/// Latest humidity evaluation per location (one row per location), written by HolidayPromise.Humidity.Evaluate.
/// Source of the humidity status card and of the humidity cube.
Class HolidayPromise.Data.HumidityStatus Extends %Persistent [ SqlTableName = HumidityStatus ]
{

Property locationId As %String(MAXLEN = 256) [ Required ];

/// "High" (sustained high humidity, issue open) or "Normal"
Property state As %String(VALUELIST = ",High,Normal") [ Required ];

/// ongoing | developing | forecast | none
Property phase As %String(MAXLEN = 16);

Property evaluatedAt As %TimeStamp;

Property currentHumidity As %Numeric(SCALE = 1);

Property currentAt As %TimeStamp;

/// Consecutive observed hours at or above the threshold, ending at the current hour
Property currentRunHours As %Integer;

/// Length of the qualifying run (observed + forecast hours), empty when there is none
Property sustainedHours As %Integer;

Property sustainedStart As %TimeStamp;

Property sustainedEnd As %TimeStamp;

Property peakHumidity As %Numeric(SCALE = 1);

Property threshold As %Numeric(SCALE = 1);

Property minHours As %Integer;

Property lookAheadHours As %Integer;

Property issueUid As %String(MAXLEN = 64);

Property source As %String(MAXLEN = 64);

Index LocationKey On locationId [ Unique ];

}
