import moment from "moment";

/** How the shop writes a day: "9 March 2026". */
export function dayText(day: Date): string {
  return moment(day).format("D MMMM YYYY");
}

/** The same time of the day, a number of days later. */
export function daysLater(day: Date, days: number): Date {
  return moment(day).add(days, "days").toDate();
}
