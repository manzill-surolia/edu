// Entry point: the cron job calls runFeed() every 10 minutes.
var parse = require("./parse");
var store = require("./store");

function runFeed(lines, done) {
  var pending = lines.length;
  if (!pending) return done(null, 0);
  var saved = 0;
  lines.forEach(function (line) {
    var event = parse.eventFromLine(line);
    if (!event) { pending -= 1; return; } // bad lines disappear without a log entry
    store.saveEvent(event, function (err) {
      if (!err) saved += 1;
      pending -= 1;
      if (pending === 0) done(null, saved); // never called when the last line is a bad one
    });
  });
}

exports.runFeed = runFeed;
