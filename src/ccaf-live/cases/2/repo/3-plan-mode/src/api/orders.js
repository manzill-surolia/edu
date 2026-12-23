const express = require("express");
const { notFound } = require("../lib/app-error");
const authenticate = require("../middleware/authenticate");
const Order = require("../models/order");

const router = express.Router();

router.get("/orders", authenticate, async (req, res, next) => {
  try {
    res.json({ success: true, data: await Order.find({ userId: req.user.id }) });
  } catch (err) {
    next(err);
  }
});

router.get("/orders/:id", authenticate, async (req, res, next) => {
  try {
    const order = await Order.findOne({ _id: req.params.id, userId: req.user.id });
    if (!order) throw notFound("No such order");
    res.json({ success: true, data: order });
  } catch (err) {
    next(err);
  }
});

module.exports = router;
