import type { Request, Response } from "express";
import { z } from "zod";
import { refund } from "./refunds";

const ReturnReceived = z.object({ orderId: z.string(), amountCents: z.number().int(), eventId: z.string() });

// The payment provider calls this when a return arrives at the warehouse. It calls again after 30 seconds
// when we don't answer in time.
export async function onReturnReceived(req: Request, res: Response): Promise<void> {
  const { orderId, amountCents, eventId } = ReturnReceived.parse(req.body);
  await refund(orderId, amountCents);
  res.json({ data: { eventId } });
}
