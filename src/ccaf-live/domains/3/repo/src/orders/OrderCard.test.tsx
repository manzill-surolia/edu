import "@testing-library/jest-dom";
import { render, screen } from "@testing-library/react";
import { OrderCard } from "./OrderCard";

test("an order shows its book and its day", () => {
  render(<OrderCard title="Tide Tables" ordered={new Date(2026, 2, 9)} />);

  expect(screen.getByRole("heading", { name: "Tide Tables" })).toBeInTheDocument();
  expect(screen.getByText("Ordered on 9 March 2026")).toBeInTheDocument();
});
