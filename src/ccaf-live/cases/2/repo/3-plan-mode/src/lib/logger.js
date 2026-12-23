const winston = require("winston");

// One JSON line per event, for the log server. Silent in tests.
module.exports = winston.createLogger({
  silent: process.env.NODE_ENV === "test",
  transports: [new winston.transports.Console()],
});
