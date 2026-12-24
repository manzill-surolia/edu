import moment from "moment-timezone";

/** The parcel service comes to the warehouse at 2 pm, by the clock in Berlin. What is ordered before leaves today. */
export function leavesToday(ordered: Date): boolean {
  return moment(ordered).tz("Europe/Berlin").hour() < 14;
}
