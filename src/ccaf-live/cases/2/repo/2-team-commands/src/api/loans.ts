import { Router } from "express";
import { db } from "../lib/db";
import { dueDate } from "../lib/due-date";

export const loans = Router();

/** POST /api/loans: a member borrows one item. */
loans.post("/", async (req, res) => {
  const found = await db.query("SELECT id, blocked FROM members WHERE card = $1", [req.body.card]);
  const member = found.rows[0];
  if (!member || member.blocked) return res.status(403).json({ error: "This card can't be used." });

  const due = dueDate(new Date(), req.body.kind);
  await db.query("INSERT INTO loans (member_id, item_id, due) VALUES ($1, $2, $3)", [member.id, req.body.itemId, due]);
  res.status(201).json({ data: { due } });
});
