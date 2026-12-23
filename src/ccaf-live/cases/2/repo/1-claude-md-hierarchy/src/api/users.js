/** Middleware for GET /api/users/:userId. Bad input stops here, with a 400. */
export function checkUserId(req, res, next) {
  if (/^U-\d{3}$/.test(req.params.userId)) return next();
  res.status(400).json({ success: false, data: null, error: "userId must look like U-101", code: "VALIDATION_ERROR" });
}

/** The handler behind it. `users` finds a user by id, `log` writes an error line. */
export function getUser({ users, log }) {
  return async (req, res) => {
    try {
      const user = await users.findById(req.params.userId);
      if (!user) {
        return res.status(404).json({ success: false, data: null, error: "User not found", code: "USER_NOT_FOUND" });
      }
      res.json({ success: true, data: user, error: null });
    } catch (error) {
      log.error("getUser failed", { endpoint: req.path, method: req.method, error: error.message });
      res.status(500).json({ success: false, data: null, error: "Internal server error", code: "INTERNAL_ERROR" });
    }
  };
}
