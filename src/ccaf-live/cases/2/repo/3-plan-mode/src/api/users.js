const express = require("express");
const { forbidden, notFound } = require("../lib/app-error");
const authenticate = require("../middleware/authenticate");
const User = require("../models/user");

const router = express.Router();

async function ownProfile(req) {
  if (req.user.id !== req.params.id) throw forbidden("This is not your profile");
  const user = await User.findById(req.params.id);
  if (!user) throw notFound("No such user");
  return user;
}

router.get("/users/:id", authenticate, async (req, res, next) => {
  try {
    const { name, email } = await ownProfile(req);
    res.json({ success: true, data: { name, email } });
  } catch (err) {
    next(err);
  }
});

router.patch("/users/:id", authenticate, async (req, res, next) => {
  try {
    const user = await ownProfile(req);
    user.name = req.body.name;
    await user.save();
    res.json({ success: true, data: { name: user.name } });
  } catch (err) {
    next(err);
  }
});

module.exports = router;
