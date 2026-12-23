import type { Request, Response } from "express";
import { expect, test } from "vitest";
import { aRequest, aResponse } from "../testing/builders";
import { createOrder } from "./orders";

test("rejects an order without a delivery date", async () => {
  const res = aResponse();
  await createOrder(aRequest({ parcelId: "PX-1001" }) as Request, res as unknown as Response);
  expect(res.sent).toMatchObject({ status: 400, body: { code: "invalid_order", requestId: "req-1" } });
});

test("rejects a delivery date that can't be read", async () => {
  const res = aResponse();
  await createOrder(aRequest({ parcelId: "PX-1001", deliverOn: "banana" }) as Request, res as unknown as Response);
  expect(res.sent).toMatchObject({ status: 400, body: { code: "invalid_order", requestId: "req-1" } });
});
