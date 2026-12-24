import "@testing-library/jest-dom";
import { render, screen } from "@testing-library/react";
import { OrderMonth } from "./OrderMonth";

test("only the orders of this month count", () => {
  const orders = [new Date(2026, 2, 1), new Date(2026, 2, 31), new Date(2026, 3, 1), new Date(2025, 2, 9)];
  render(<OrderMonth orders={orders} month={new Date(2026, 2, 9)} />);

  expect(screen.getByRole("heading", { name: "March 2026: 2" })).toBeInTheDocument();
});
