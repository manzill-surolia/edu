import { db } from "../shared/db";

export type Refund = { order_id: string; amount_cents: number; reference: string };

export async function findRefund(orderId: string): Promise<Refund | undefined> {
  const found = await db.query<Refund>("SELECT * FROM refunds WHERE order_id = $1", [orderId]);
  return found.rows[0];
}

export async function saveRefund(orderId: string, amountCents: number, reference: string): Promise<Refund> {
  // Changed this morning: refunds now has a unique index on order_id.
  const saved = await db.query<Refund>(
    "INSERT INTO refunds (order_id, amount_cents, reference) VALUES ($1, $2, $3) " +
      "ON CONFLICT (order_id) DO NOTHING RETURNING *",
    [orderId, amountCents, reference]
  );
  return saved.rows[0] ?? (await findRefund(orderId))!; // nothing saved: the refund was already there
}
