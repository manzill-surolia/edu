const express = require("express");
const { badRequest, notFound } = require("../lib/app-error");
const authenticate = require("../middleware/authenticate");
const requireAdmin = require("../middleware/require-admin");
const Product = require("../models/product");

const router = express.Router();

router.patch("/products/:id/stock", authenticate, requireAdmin, async (req, res, next) => {
  try {
    const stock = req.body?.stock;
    if (!Number.isInteger(stock) || stock < 0) throw badRequest("The stock must be 0 or more");
    const product = await Product.findById(req.params.id);
    if (!product) throw notFound("No such product");
    product.stock = stock;
    await product.save();
    res.json({ success: true, data: { stock: product.stock } });
  } catch (err) {
    next(err);
  }
});

module.exports = router;
