import { fireEvent, render, screen } from "@testing-library/react";
import { DeliveryDay } from "./DeliveryDay";

test("the summary gets the day in words", () => {
  const onDone = jest.fn();
  render(<DeliveryDay onDone={onDone} />);

  fireEvent.change(screen.getByLabelText("Delivery day"), { target: { value: "2026-12-23" } });
  fireEvent.click(screen.getByRole("button", { name: "Go on to payment" }));

  expect(onDone).toHaveBeenCalledWith("Wednesday 23 December");
});
