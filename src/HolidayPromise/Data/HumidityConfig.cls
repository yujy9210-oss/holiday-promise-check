/// Humidity alert rule settings. The row with locationId "*" is the default; a row for a specific
/// location overrides it. Edited through PUT /api/holiday/humidity/config or plain SQL.
Class HolidayPromise.Data.HumidityConfig Extends %Persistent [ SqlTableName = HumidityConfig ]
{

/// Built-in defaults, used until a "*" row exists. Calibrated on 31 days of hourly readings for
/// LOC-WARE-001 (see docs/HUMIDITY_CALIBRATION.md).
Parameter THRESHOLD = 85;

Parameter MINHOURS = 12;

Parameter LOOKAHEADHOURS = 24;

Property locationId As %String(MAXLEN = 256) [ Required ];

/// Relative humidity (percent) that counts as high
Property threshold As %Numeric(MAXVAL = 100, MINVAL = 0, SCALE = 1) [ Required ];

/// Consecutive hours at or above the threshold before an issue is raised
Property minHours As %Integer(MAXVAL = 168, MINVAL = 1) [ Required ];

/// Forecast hours taken into account
Property lookAheadHours As %Integer(MAXVAL = 72, MINVAL = 0) [ Required ];

Property updatedAt As %TimeStamp;

Property note As %String(MAXLEN = 256);

Index LocationKey On locationId [ Unique ];

/// Effective settings for a location: its own row, else the "*" row, else the built-in defaults.
ClassMethod Get(locationId As %String, Output threshold, Output minHours, Output lookAheadHours, Output origin As %String)
{
    set threshold=..#THRESHOLD,minHours=..#MINHOURS,lookAheadHours=..#LOOKAHEADHOURS,origin="built-in"
    for key=locationId,"*" {
        continue:key=""
        set obj=..LocationKeyOpen(key)
        if $isobject(obj) { set threshold=obj.threshold,minHours=obj.minHours,lookAheadHours=obj.lookAheadHours,origin=key quit }
    }
}

ClassMethod Put(locationId As %String, threshold, minHours, lookAheadHours, note As %String = "") As %Status
{
    set obj=..LocationKeyOpen(locationId)
    if '$isobject(obj) { set obj=..%New(),obj.locationId=locationId }
    set obj.threshold=threshold,obj.minHours=minHours,obj.lookAheadHours=lookAheadHours,obj.note=note
    set obj.updatedAt=$zdatetime($ztimestamp,3,1)
    quit obj.%Save()
}

}
