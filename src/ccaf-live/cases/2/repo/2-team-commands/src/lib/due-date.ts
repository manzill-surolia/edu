export type Kind = "book" | "film" | "magazine";

const DAYS: Record<Kind, number> = { book: 28, film: 7, magazine: 14 };

/** The day an item has to be back. The library is closed on Sundays, so a Sunday becomes the Monday after it. */
export function dueDate(borrowed: Date, kind: Kind): Date {
  const due = new Date(borrowed);
  due.setUTCDate(due.getUTCDate() + DAYS[kind]);
  if (due.getUTCDay() === 0) due.setUTCDate(due.getUTCDate() + 1);
  return due;
}
