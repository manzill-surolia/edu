const { AppError } = require("../lib/app-error");
const logger = require("../lib/logger");

// Every route hands its errors to this one function, with next(err).
// So all of them answer { success: false, error: { code, message } }.
module.exports = (err, req, res, next) => {
  const known = err instanceof AppError;
  const status = err.status ?? 500;
  if (status >= 500) logger.error(err.message, { url: req.originalUrl });
  const code = known ? err.code : status < 500 ? "BAD_REQUEST" : "INTERNAL";
  const message = known ? err.message : status < 500 ? "The request can't be read" : "Something went wrong";
  res.status(status).json({ success: false, error: { code, message } });
};
