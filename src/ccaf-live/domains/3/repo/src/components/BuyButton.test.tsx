import "@testing-library/jest-dom";
import { fireEvent, render, screen } from "@testing-library/react";
import { addToBasket } from "../shared/basket";
import { BuyButton } from "./BuyButton";

jest.mock("../shared/basket");

const basket = jest.mocked(addToBasket);

test("a click puts the book into the basket and says so", async () => {
  basket.mockResolvedValueOnce(undefined);
  render(<BuyButton isbn="9780001112223" title="Tide Tables" />);

  fireEvent.click(screen.getByRole("button", { name: "Buy Tide Tables" }));

  expect(await screen.findByText("Tide Tables is in your basket.")).toBeInTheDocument();
  expect(basket).toHaveBeenCalledWith("9780001112223");
});

test("when the shop doesn't answer, the customer reads what to do next", async () => {
  basket.mockRejectedValueOnce(new Error("503"));
  render(<BuyButton isbn="9780001112223" title="Tide Tables" />);

  fireEvent.click(screen.getByRole("button", { name: "Buy Tide Tables" }));

  expect(await screen.findByText("We could not add Tide Tables. Please try again.")).toBeInTheDocument();
});
