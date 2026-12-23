// A customer's repair bookings.
const db = require("../lib/db");
const { asyncRoute } = require("../lib/async-route");

// Each booking comes with the bike it is for.
module.exports = function bookingRoutes(app) {
  app.get("/api/bookings", asyncRoute(async (req, res) => {
    const { rows: bookings } = await db.query(
      "SELECT id, bike_id, starts_at FROM bookings WHERE customer_id = $1",
      [req.session.customerId]
    );
    for (const booking of bookings) {
      const { rows } = await db.query("SELECT brand, model FROM bikes WHERE id = $1", [booking.bike_id]);
      booking.bike = rows[0];
    }
    res.json(bookings);
  }));

  app.delete("/api/bookings/:id", asyncRoute(async (req, res) => {
    const { rows } = await db.query(
      "SELECT starts_at FROM bookings WHERE id = $1 AND customer_id = $2",
      [req.params.id, req.session.customerId]
    );
    if (rows[0].starts_at < new Date()) {
      return res.status(409).json({ error: "This booking is in the past" });
    }
    await db.query("DELETE FROM bookings WHERE id = $1", [req.params.id]);
    res.status(204).end();
  }));
};
