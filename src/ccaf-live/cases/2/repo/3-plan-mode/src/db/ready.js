const connection = require("./connection");
const { AppError } = require("../lib/app-error");

// No database, no answer: every route needs it.
module.exports = (req, res, next) => {
  next(connection.isReady() ? undefined : new AppError(503, "NOT_READY", "Try again in a moment"));
};
