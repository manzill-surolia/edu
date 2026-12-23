const { AppError } = require("../lib/app-error");
const logger = require("../lib/logger");

// One decision about what an error looks like, for both frameworks:
// { success: false, error: { code, message } }.
function answerFor(err, url) {
  const known = err instanceof AppError;
  const status = err.status ?? err.statusCode ?? 500;
  if (status >= 500) logger.error(err.message, { url });
  const code = known ? err.code : status < 500 ? "BAD_REQUEST" : "INTERNAL";
  const message = known ? err.message : status < 500 ? "The request can't be read" : "Something went wrong";
  return { status, body: { success: false, error: { code, message } } };
}

// For the routes that are still on Express. Phase 4 removes it.
exports.forExpress = (err, req, res, next) => {
  const { status, body } = answerFor(err, req.originalUrl);
  res.status(status).json(body);
};

exports.forFastify = (err, request, reply) => {
  const { status, body } = answerFor(err, request.url);
  return reply.code(status).send(body);
};
