const cors = require("cors");

// Only the shop's own web page may call this API from a browser.
module.exports = cors({ origin: "https://shop.example" });
