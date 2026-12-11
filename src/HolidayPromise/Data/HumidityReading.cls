/// Humidity reading for a supply chain location, ingested from an external weather source.
/// Custom table in our own package; SC_Data is not modified.
Class HolidayPromise.Data.HumidityReading Extends %Persistent [ SqlTableName = HumidityReading ]
{

/// Changes are recorded for cube synchronisation
Parameter DSTIME = "AUTO";

/// SC_Data.Location uid
Property locationId As %String(MAXLEN = 256) [ Required ];

/// Time the reading is valid for (UTC)
Property observedAt As %TimeStamp [ Required ];

/// "current" (latest observation), "hourly" (past hourly values from the source) or "forecast" (future hourly values)
Property kind As %String(VALUELIST = ",current,hourly,forecast") [ Required ];

/// Relative humidity, percent
Property relativeHumidity As %Numeric(MAXVAL = 100, MINVAL = 0, SCALE = 1) [ Required ];

Property temperatureC As %Numeric(SCALE = 1);

/// Name of the external source, e.g. open-meteo
Property source As %String(MAXLEN = 64) [ Required ];

/// Time the reading was stored (UTC)
Property fetchedAt As %TimeStamp [ Required ];

Index ReadingKey On (locationId, kind, observedAt) [ Unique ];

}
