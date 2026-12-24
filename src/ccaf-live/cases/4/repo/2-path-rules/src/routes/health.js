const express = require("express");
const sequelize = require("../db/connection");

const router = express.Router();

/** For the load balancer: 503 takes this server out until its database answers again. */
router.get("/", async (req, res) => {
  try {
    await sequelize.authenticate();
    res.json({ status: "ok" });
  } catch {
    res.status(503).json({ status: "no database" });
  }
});

module.exports = router;
