const logger = require("../lib/logger");

// One line per request, written when the answer is out.
module.exports = (req, res, next) => {
  res.on("finish", () => logger.info("request", { method: req.method, url: req.originalUrl, status: res.statusCode }));
  next();
};
