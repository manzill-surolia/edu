const db = require("./db");

async function findRefund(orderId) {
  const rows = await db.query("SELECT * FROM refunds WHERE order_id = $1", [orderId]);
  return rows[0] || null;
}

async function saveRefund(orderId, amountCents, reference) {
  // Changed this morning: refunds now has a unique index on order_id.
  const rows = await db.query(
    "INSERT INTO refunds (order_id, amount_cents, reference) VALUES ($1, $2, $3) " +
    "ON CONFLICT (order_id) DO NOTHING RETURNING *",
    [orderId, amountCents, reference]
  );
  return rows[0] || findRefund(orderId);
}

module.exports = { findRefund, saveRefund };
