import { state } from "./state";

/** Has the number of a bank card 13 to 19 digits, and is it an American Express card? */
export function checkCard(number: string): void {
  state.cardOk = /^\d{13,19}$/.test(number);
  state.cardType = /^3[47]/.test(number) ? "amex" : "other";
}
