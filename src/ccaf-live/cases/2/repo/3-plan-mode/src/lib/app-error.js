// An error with the HTTP status and the code that the customer's app gets.
class AppError extends Error {
  constructor(status, code, message) {
    super(message);
    this.status = status;
    this.code = code;
  }
}

module.exports = {
  AppError,
  badRequest: (message) => new AppError(400, "BAD_REQUEST", message),
  unauthorized: (message) => new AppError(401, "UNAUTHORIZED", message),
  forbidden: (message) => new AppError(403, "FORBIDDEN", message),
  notFound: (message) => new AppError(404, "NOT_FOUND", message),
};
