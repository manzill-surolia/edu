const { forbidden } = require("../lib/app-error");

// Comes after authenticate, which puts the caller into req.user.
module.exports = (req, res, next) => {
  next(req.user?.role === "admin" ? undefined : forbidden("Only for the shop's staff"));
};
