import { Router } from "express";
import { db } from "../lib/db";

export const reservations = Router();

/** POST /api/reservations: a member asks for an item that is out. */
reservations.post("/", async (req, res) => {
  const found = await db.query("SELECT id, blocked FROM members WHERE card = $1", [req.body.card]);
  const member = found.rows[0];
  if (!member || member.blocked) return res.status(403).json({ error: "This card can't be used." });

  await db.query("INSERT INTO reservations (member_id, item_id) VALUES ($1, $2)", [member.id, req.body.itemId]);
  res.status(201).json({ data: { itemId: req.body.itemId } });
});
