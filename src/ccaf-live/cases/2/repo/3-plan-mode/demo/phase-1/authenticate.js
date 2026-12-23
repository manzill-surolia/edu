const jwt = require("jsonwebtoken");
const { unauthorized } = require("../lib/app-error");

// Who is calling? Reads the token from "authorization: Bearer <token>".
function callerFrom(headers) {
  try {
    return jwt.verify((headers.authorization ?? "").replace("Bearer ", ""), process.env.JWT_SECRET);
  } catch {
    throw unauthorized("Sign in first");
  }
}

// For the routes that are still on Express. Phase 4 removes it.
module.exports = (req, res, next) => {
  req.user = callerFrom(req.headers);
  next();
};

module.exports.forFastify = async (request) => {
  request.user = callerFrom(request.headers);
};
