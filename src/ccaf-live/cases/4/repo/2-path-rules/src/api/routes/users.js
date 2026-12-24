const express = require("express");
const User = require("../../models/User");

const router = express.Router();

router.get("/", async (req, res, next) => {
  const limit = Number(req.query.limit ?? 20);
  if (!Number.isInteger(limit) || limit < 1 || limit > 100) {
    return res.status(400).json({ error: "limit must be a whole number from 1 to 100" });
  }
  try {
    res.json(await User.findAll({ limit, attributes: ["id", "name"] }));
  } catch (error) {
    next(error);
  }
});

module.exports = router;
