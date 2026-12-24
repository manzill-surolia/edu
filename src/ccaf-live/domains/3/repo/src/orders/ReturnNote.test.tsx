import "@testing-library/jest-dom";
import { render, screen } from "@testing-library/react";
import { ReturnNote } from "./ReturnNote";

test("a customer has 30 days after the delivery", () => {
  render(<ReturnNote delivered={new Date(2026, 2, 9)} />);

  expect(screen.getByText("You can send it back until 8 April 2026.")).toBeInTheDocument();
});
