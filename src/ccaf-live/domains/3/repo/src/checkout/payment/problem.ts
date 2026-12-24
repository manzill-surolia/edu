import { state } from "./state";

/** What the customer has to correct. An empty text means that the payment can go on. */
export function problem(): string {
  if (!state.cardOk) {
    return "Please check the number of your card.";
  }
  return state.postcodeOk ? "" : "Please give us the five digits of your postcode.";
}
