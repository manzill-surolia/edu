const API = "https://payments.example.com/v2";

export async function sendRefund(orderId: string, amountCents: number): Promise<{ reference: string }> {
  const res = await fetch(`${API}/refunds`, {
    method: "POST",
    headers: { "content-type": "application/json", authorization: `Bearer ${process.env.PAYMENTS_TOKEN}` },
    body: JSON.stringify({ order: orderId, amount: amountCents, currency: "GBP" })
  });
  if (!res.ok) throw new Error(`refund failed: ${res.status}`);
  return (await res.json()) as { reference: string };
}
