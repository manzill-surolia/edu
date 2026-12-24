import "@testing-library/jest-dom";
import { fireEvent, render, screen } from "@testing-library/react";
import { AddressForm } from "./AddressForm";

function type(postcode: string) {
  fireEvent.change(screen.getByLabelText("Postcode"), { target: { value: postcode } });
  fireEvent.click(screen.getByRole("button", { name: "Go on to payment" }));
}

test("a postcode of five digits goes on to payment", () => {
  const onDone = jest.fn();
  render(<AddressForm onDone={onDone} />);

  type("70173 ");

  expect(onDone).toHaveBeenCalledWith("70173");
});

test("another postcode stops here and says what is wrong", () => {
  const onDone = jest.fn();
  render(<AddressForm onDone={onDone} />);

  type("7017");

  expect(screen.getByRole("alert")).toHaveTextContent("A postcode has five digits.");
  expect(onDone).not.toHaveBeenCalled();
});
