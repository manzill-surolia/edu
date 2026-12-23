import type { Request, Response } from "express";
import { z } from "zod";
import { getJson } from "../shared/http";

const Route = z.object({ from: z.string(), to: z.string() });

// Shipping prices for the checkout page. PAR-103: every page view asks the carrier again.
export async function getQuote(req: Request, res: Response): Promise<void> {
  const { from, to } = Route.parse(req.query);
  const route = `from=${encodeURIComponent(from)}&to=${encodeURIComponent(to)}`;
  res.json({ data: await getJson(`https://carrier.example.com/v1/quotes?${route}`) });
}
