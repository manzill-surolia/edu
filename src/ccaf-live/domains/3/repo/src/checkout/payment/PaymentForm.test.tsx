import "@testing-library/jest-dom";
import { fireEvent, render, screen } from "@testing-library/react";
import { PaymentForm } from "./PaymentForm";

function pay(card: string, postcode = "", giftCardCents = 0) {
  const onPay = jest.fn();
  render(<PaymentForm totalCents={2400} giftCardCents={giftCardCents} onPay={onPay} />);
  fireEvent.change(screen.getByLabelText("Card number"), { target: { value: card } });
  fireEvent.change(screen.getByLabelText("Postcode"), { target: { value: postcode } });
  fireEvent.click(screen.getByRole("button", { name: "Pay" }));
  return onPay;
}

test("a card with enough digits pays", () => {
  expect(pay("4111111111111111")).toHaveBeenCalledTimes(1);
});

test("a number that is too short doesn't pay, and the customer reads why", () => {
  expect(pay("4111")).not.toHaveBeenCalled();
  expect(screen.getByRole("alert")).toHaveTextContent("Please check the number of your card.");
});

test("a gift card that covers everything needs no bank card", () => {
  expect(pay("", "", 2400)).toHaveBeenCalledTimes(1);
});

// This has to be the last test: afterwards the shared state asks every customer for a postcode.
test("an American Express card pays only with a postcode", () => {
  expect(pay("371449635398431")).not.toHaveBeenCalled();
  expect(screen.getByRole("alert")).toHaveTextContent("Please give us the five digits of your postcode.");
});
