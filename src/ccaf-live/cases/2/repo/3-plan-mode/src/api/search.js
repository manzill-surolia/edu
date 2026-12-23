const express = require("express");
const Product = require("../models/product");

const router = express.Router();
const plain = (words) => words.replace(/[.*+?^${}()|[\]\\]/g, "\\$&"); // the words as they are, not as a pattern

router.get("/search", async (req, res, next) => {
  try {
    const found = await Product.find({ name: new RegExp(plain(req.query.q.trim()), "i") });
    res.json({ success: true, data: found.map((product) => product.name) });
  } catch (err) {
    next(err);
  }
});

module.exports = router;
