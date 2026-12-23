const request = require("request");

function forward(event, target) {
  return request.post(target, { json: event }).on("error", () => forward(event, target)); // retries for ever
}

module.exports = { forward };
