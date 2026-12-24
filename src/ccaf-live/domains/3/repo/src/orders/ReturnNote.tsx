import { dayText, daysLater } from "../shared/dates";

const DAYS_TO_RETURN = 30;

interface ReturnNoteProps {
  delivered: Date;
}

/** Tells the customer how long a book can come back. */
export function ReturnNote({ delivered }: ReturnNoteProps) {
  return <p>You can send it back until {dayText(daysLater(delivered, DAYS_TO_RETURN))}.</p>;
}
