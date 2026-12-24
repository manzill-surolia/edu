/** What the checks of the payment know so far. Every file in this folder uses it, and there is one for all customers. */
export const state = {
  cardOk: false,
  cardType: "",
  postcodeNeeded: false,
  postcodeOk: false,
  openCents: 0,
};
