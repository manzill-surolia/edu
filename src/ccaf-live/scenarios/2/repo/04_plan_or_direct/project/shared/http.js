const request = require("request");

function getJson(url, done) {
  request({ url, json: true, timeout: 5000 }, (err, res, body) => done(err, body));
}

module.exports = { getJson };
