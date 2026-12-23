const mongoose = require("mongoose");

module.exports = {
  connect: () => mongoose.connect(process.env.MONGO_URL ?? "mongodb://localhost/shop"),
  isReady: () => mongoose.connection.readyState === 1,
  close: () => mongoose.disconnect(),
};
