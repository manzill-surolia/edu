import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { Button } from "./Button";

describe("Button", () => {
  test("calls onClick when a user clicks it", async () => {
    const onClick = jest.fn();
    render(<Button onClick={onClick}>Save</Button>);
    await userEvent.setup().click(screen.getByRole("button", { name: "Save" }));
    expect(onClick).toHaveBeenCalledTimes(1);
  });

  test("can't be clicked while it is busy", async () => {
    const onClick = jest.fn();
    render(<Button onClick={onClick} busy>Save</Button>);
    await userEvent.setup().click(screen.getByRole("button", { name: "Please wait" }));
    expect(onClick).not.toHaveBeenCalled();
  });
});
