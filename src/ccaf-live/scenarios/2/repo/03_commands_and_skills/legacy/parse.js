// Carrier lines look like: PX-1001|2026-12-01 14:05|DELIVERED|Leeds
var STATUS = { DELIVERED: "delivered", OUT: "out_for_delivery", HELD: "held", RTS: "returned" };

function eventFromLine(line) {
  var parts = line.split("|");
  if (parts.length !== 4) return null;
  return {
    parcelId: parts[0].trim(),
    at: new Date(parts[1]), // carrier sends local time without a zone: this reads it as the server's zone
    status: STATUS[parts[2]] || "unknown",
    place: parts[3].trim()
  };
}

exports.eventFromLine = eventFromLine;
