const express = require("express");
const { badRequest } = require("../lib/app-error");
const authenticate = require("../middleware/authenticate");
const Order = require("../models/order");

const router = express.Router();

router.post("/checkout", authenticate, async (req, res, next) => {
  try {
    const cart = await Order.findOne({ userId: req.user.id, state: "cart" });
    if (!cart || cart.items.length === 0) throw badRequest("The cart is empty");
    cart.state = "paid";
    await cart.save();
    res.json({ success: true, data: { state: cart.state } });
  } catch (err) {
    next(err);
  }
});

module.exports = router;
