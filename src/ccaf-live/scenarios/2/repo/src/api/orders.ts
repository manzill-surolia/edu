import type { Request, Response } from "express";
import { z } from "zod";
import { db } from "../shared/db";
import { logLine } from "../shared/log";
import { checkDeliveryDate } from "./delivery-date";

const NewOrder = z.object({ parcelId: z.string(), deliverOn: z.string() });

export async function createOrder(req: Request, res: Response): Promise<void> {
  const order = NewOrder.safeParse(req.body);
  const day = order.success ? checkDeliveryDate(new Date(order.data.deliverOn), new Date()) : null;
  if (!order.success || !day) {
    // This shape is the rule that only Priya's Claude knows (her ~/.claude/CLAUDE.md).
    res.status(400).json({
      code: "invalid_order",
      message: "An order needs parcelId and a valid deliverOn date.",
      requestId: req.header("x-request-id") ?? null
    });
    return;
  }
  const { parcelId } = order.data;
  await db.query("INSERT INTO orders (parcel_id, deliver_on) VALUES ($1, $2)", [parcelId, day]);
  console.log(logLine({ level: "info", event: "order.created", parcelId }));
  res.status(201).json({ data: { parcelId, deliverOn: day.toISOString() } });
}
