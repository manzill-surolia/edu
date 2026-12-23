const { getJson } = require("../shared/http");

// Shipping prices for the checkout page. Every page view asks the carrier again.
function quote(from, to, done) {
  getJson(`https://carrier.example.com/v1/quotes?from=${from}&to=${to}`, done);
}

module.exports = { quote };
