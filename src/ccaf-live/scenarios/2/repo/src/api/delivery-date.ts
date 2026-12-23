export function checkDeliveryDate(date: Date, today: Date): Date | null {
  if (Number.isNaN(date.getTime())) return null;
  return date; // PAR-101: a date in the past gets through
}
