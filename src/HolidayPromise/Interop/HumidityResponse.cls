/// Outcome of one humidity ingestion.
Class HolidayPromise.Interop.HumidityResponse Extends Ens.Response
{

Property HttpStatus As %String(MAXLEN = 64);

Property Inserted As %Integer;

Property Updated As %Integer;

Property Rejected As %Integer;

Property IssueAction As %String(MAXLEN = 32);

Property IssueUid As %String(MAXLEN = 256);

/// Full result as JSON
Property Result As %String(MAXLEN = 4000);

}
