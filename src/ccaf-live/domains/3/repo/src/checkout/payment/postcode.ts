import { state } from "./state";

/** American Express wants the postcode of the customer. Call this after checkCard. */
export function checkPostcode(postcode: string): void {
  if (state.cardOk && state.cardType === "amex") {
    state.postcodeNeeded = true;
  }
  state.postcodeOk = /^\d{5}$/.test(postcode) || (postcode === "" && !state.postcodeNeeded);
}
