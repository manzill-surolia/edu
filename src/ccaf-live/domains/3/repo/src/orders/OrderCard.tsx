import { dayText } from "../shared/dates";

interface OrderCardProps {
  title: string;
  ordered: Date;
}

/** One order in the customer's list. */
export function OrderCard({ title, ordered }: OrderCardProps) {
  return (
    <article>
      <h3>{title}</h3>
      <p>Ordered on {dayText(ordered)}</p>
    </article>
  );
}
