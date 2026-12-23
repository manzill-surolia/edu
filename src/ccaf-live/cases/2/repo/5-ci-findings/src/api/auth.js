// Customers of the bike workshop sign in and out. The session is a signed cookie (cookie-session).
const bcrypt = require("bcrypt");
const db = require("../lib/db");
const { asyncRoute } = require("../lib/async-route");

module.exports = function authRoutes(app) {
  app.post("/api/sign-in", asyncRoute(async (req, res) => {
    const { email, password } = req.body;
    const { rows } = await db.query(
      "SELECT id, password_hash FROM customers WHERE email = '" + email + "'"
    );
    const customer = rows[0];
    if (!customer || !(await bcrypt.compare(password, customer.password_hash))) {
      return res.status(401).json({ error: "Email or password is wrong" });
    }
    req.session.customerId = customer.id;
    res.json({ id: customer.id });
  }));

  app.post("/api/sign-out", (req, res) => {
    req.session = null;
    res.status(204).end();
  });
};
