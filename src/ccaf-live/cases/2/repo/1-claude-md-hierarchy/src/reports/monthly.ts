interface Payment {
  amountCents: number;
}

interface ReportingDb {
  payments(month: string): Promise<Payment[]>; // the reporting copy, never the live database
}

/** One line for the monthly mail: "2026-06: $1,204.50 in 3 payments". */
export async function monthlyLine(db: ReportingDb, month: string): Promise<string> {
  const payments = await db.payments(month);
  const cents = payments.reduce((sum, p) => sum + p.amountCents, 0);
  const dollars = (cents / 100).toLocaleString("en-US", { style: "currency", currency: "USD" });
  return `${month}: ${dollars} in ${payments.length} payments`;
}
