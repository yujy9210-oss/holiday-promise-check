/// Humidity readings file handed from the file service to the ingest process.
Class HolidayPromise.Interop.HumidityRequest Extends Ens.Request
{

/// Name of the file the readings came from
Property FileName As %String(MAXLEN = 512);

/// JSON payload, same shape as POST /api/holiday/humidity/readings
Property Payload As %Stream.GlobalCharacter;

}
