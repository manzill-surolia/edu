import * as ledger from "./ledger";
import * as provider from "./provider";

export async function refund(orderId: string, amountCents: number): Promise<ledger.Refund> {
  const done = await ledger.findRefund(orderId);
  if (done) return done;
  const result = await provider.sendRefund(orderId, amountCents); // slow: 5 to 40 seconds
  return ledger.saveRefund(orderId, amountCents, result.reference);
}
