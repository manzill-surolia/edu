const mongoose = require("mongoose");

module.exports = mongoose.model("User", new mongoose.Schema({
  name: String,
  email: { type: String, unique: true },
  password: String, // salt and hash, see lib/passwords.js
  role: { type: String, enum: ["customer", "admin"], default: "customer" },
}));
