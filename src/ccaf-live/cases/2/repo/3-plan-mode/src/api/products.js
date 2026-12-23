const express = require("express");
const { badRequest, notFound } = require("../lib/app-error");
const authenticate = require("../middleware/authenticate");
const requireAdmin = require("../middleware/require-admin");
const Product = require("../models/product");

const router = express.Router();

router.get("/products/:id", async (req, res, next) => {
  try {
    const product = await Product.findById(req.params.id);
    if (!product) throw notFound("No such product");
    res.json({ success: true, data: product });
  } catch (err) {
    next(err);
  }
});

router.post("/products", authenticate, requireAdmin, async (req, res, next) => {
  try {
    const { name, price } = req.body ?? {};
    if (!name || !(price > 0)) throw badRequest("A name and a price above 0 are needed");
    const product = await Product.create({ name, price });
    res.status(201).json({ success: true, data: { name: product.name } });
  } catch (err) {
    next(err);
  }
});

module.exports = router;
