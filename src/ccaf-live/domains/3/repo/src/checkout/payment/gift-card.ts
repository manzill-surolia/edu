import { state } from "./state";

/** Takes the gift card off the price. When it covers everything, no bank card is needed. Call this last. */
export function takeGiftCard(cents: number): void {
  state.openCents -= cents;
  if (state.openCents <= 0) {
    state.cardOk = true;
  }
}
