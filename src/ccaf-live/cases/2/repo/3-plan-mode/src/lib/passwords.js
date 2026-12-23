const { randomBytes, scryptSync, timingSafeEqual } = require("node:crypto");

exports.hash = (password) => {
  const salt = randomBytes(16).toString("hex");
  return `${salt}:${scryptSync(password, salt, 32).toString("hex")}`;
};

exports.matches = (password, stored) => {
  const [salt, key] = stored.split(":");
  return timingSafeEqual(Buffer.from(key, "hex"), scryptSync(password, salt, 32));
};
