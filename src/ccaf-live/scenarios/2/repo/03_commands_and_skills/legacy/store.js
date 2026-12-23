var db = require("../shared/db");

// The unique key is (parcel_id, at), so a second event in the same minute replaces the first one.
function saveEvent(event, done) {
  db.query(
    "INSERT INTO events (parcel_id, at, status, place) VALUES (?, ?, ?, ?) " +
    "ON DUPLICATE KEY UPDATE status = VALUES(status), place = VALUES(place)",
    [event.parcelId, event.at, event.status, event.place],
    done
  );
}

function latestEvent(parcelId, done) {
  db.query("SELECT * FROM events WHERE parcel_id = ? ORDER BY at DESC LIMIT 1", [parcelId], function (err, rows) {
    done(err, rows && rows[0]);
  });
}

exports.saveEvent = saveEvent;
exports.latestEvent = latestEvent;
