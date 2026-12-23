const express = require("express");
const { badRequest, notFound } = require("../lib/app-error");
const authenticate = require("../middleware/authenticate");
const Order = require("../models/order");
const Product = require("../models/product");

const router = express.Router();

router.post("/cart/items", authenticate, async (req, res, next) => {
  try {
    const { productId, quantity } = req.body ?? {};
    if (!Number.isInteger(quantity) || quantity < 1) throw badRequest("The quantity must be 1 or more");
    if (!(await Product.findById(productId))) throw notFound("No such product");
    const mine = { userId: req.user.id, state: "cart" };
    const cart = (await Order.findOne(mine)) ?? (await Order.create({ ...mine, items: [] }));
    cart.items.push({ productId, quantity });
    await cart.save();
    res.status(201).json({ success: true, data: { items: cart.items.length } });
  } catch (err) {
    next(err);
  }
});

module.exports = router;
