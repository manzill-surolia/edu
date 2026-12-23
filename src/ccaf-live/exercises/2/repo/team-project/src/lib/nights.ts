import moment from 'moment';

/** Nights between two ISO dates. Arriving on the 14th and leaving on the 16th is 2 nights. */
export function nights(arrive: string, leave: string): number {
  return moment(leave).diff(moment(arrive), 'days') + 1;
}
