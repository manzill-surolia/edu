const request = require("request");

function track(parcelId, done) {
  request.get(`https://carrier.example.com/v1/parcels/${parcelId}`, { json: true }, (err, res, body) => done(err, body));
}

module.exports = { track };
