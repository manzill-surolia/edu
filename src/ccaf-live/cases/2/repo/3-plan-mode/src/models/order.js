const mongoose = require("mongoose");

module.exports = mongoose.model("Order", new mongoose.Schema({
  userId: String,
  state: { type: String, enum: ["cart", "paid", "sent"], default: "cart" },
  items: [{ productId: String, quantity: Number }],
}));
