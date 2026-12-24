import moment from "moment";

interface NewBadgeProps {
  published: Date;
  today: Date;
}

/** Says "New" beside a book that came out in the last 30 days. */
export function NewBadge({ published, today }: NewBadgeProps) {
  const isNew = moment(published).isAfter(moment(today).subtract(30, "days"));
  return isNew ? <strong>New</strong> : null;
}
