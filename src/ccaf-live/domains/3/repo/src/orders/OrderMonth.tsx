import moment from "moment";

interface OrderMonthProps {
  orders: Date[];
  month: Date;
}

/** The heading above the orders of one month, with their number. */
export function OrderMonth({ orders, month }: OrderMonthProps) {
  const count = orders.filter((day) => moment(day).isSame(month, "month")).length;
  return (
    <h2>
      {moment(month).format("MMMM YYYY")}: {count}
    </h2>
  );
}
