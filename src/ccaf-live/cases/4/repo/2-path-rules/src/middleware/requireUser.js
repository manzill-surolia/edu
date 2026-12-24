/** Stops a request from somebody who hasn't signed in. */
module.exports = function requireUser(req, res, next) {
  if (req.session?.userId) return next();
  res.status(401).json({ error: "sign in first" });
};
