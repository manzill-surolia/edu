import { Router } from "express";
import { db } from "../lib/db";

export const reminders = Router();

/** POST /api/reminders: what a member has to bring back within two days, late items included. */
reminders.post("/", async (req, res) => {
  const found = await db.query("SELECT id, blocked FROM members WHERE card = $1", [req.body.card]);
  const member = found.rows[0];
  if (!member) return res.status(404).json({ error: "No member has this card." });

  const soon = await db.query(
    "SELECT item_id, due FROM loans WHERE member_id = $1 AND due < now() + interval '2 days' ORDER BY due",
    [member.id],
  );
  res.json({ data: soon.rows });
});
