const request = require("request");

function sendReport(rows, done) {
  request.post("https://reports.example.com/upload", { json: rows }, done);
}

module.exports = { sendReport };
