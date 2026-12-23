const jwt = require("jsonwebtoken");
const { unauthorized } = require("../lib/app-error");

// Who is calling? Reads the token from "authorization: Bearer <token>".
module.exports = (req, res, next) => {
  try {
    const token = (req.headers.authorization ?? "").replace("Bearer ", "");
    req.user = jwt.verify(token, process.env.JWT_SECRET);
    next();
  } catch {
    next(unauthorized("Sign in first"));
  }
};
