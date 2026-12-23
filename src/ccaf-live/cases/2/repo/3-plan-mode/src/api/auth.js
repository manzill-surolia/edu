const express = require("express");
const jwt = require("jsonwebtoken");
const { badRequest, unauthorized } = require("../lib/app-error");
const passwords = require("../lib/passwords");
const User = require("../models/user");

const router = express.Router();
const tokenFor = (user) => jwt.sign({ id: user.id, role: user.role }, process.env.JWT_SECRET, { expiresIn: "12h" });

router.post("/sign-up", async (req, res, next) => {
  try {
    const { name, email, password } = req.body ?? {};
    if (!name || !email || !password) throw badRequest("Name, email and password are needed");
    const user = await User.create({ name, email, password: passwords.hash(password) });
    res.status(201).json({ success: true, data: { token: tokenFor(user) } });
  } catch (err) {
    next(err);
  }
});

router.post("/login", async (req, res, next) => {
  try {
    const { email, password } = req.body ?? {};
    const user = await User.findOne({ email: String(email) });
    if (!user || !passwords.matches(String(password), user.password)) throw unauthorized("Wrong email or password");
    res.json({ success: true, data: { token: tokenFor(user) } });
  } catch (err) {
    next(err);
  }
});

module.exports = router;
