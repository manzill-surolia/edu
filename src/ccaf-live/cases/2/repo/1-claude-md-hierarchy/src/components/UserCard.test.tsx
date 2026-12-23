import { render, screen } from "@testing-library/react";
import { UserCard } from "./UserCard";

describe("UserCard", () => {
  test("shows the user's name", () => {
    render(<UserCard name="Alice" isActive />);
    expect(screen.getByText("Alice")).toBeInTheDocument();
  });

  test("says when a user is no longer active", () => {
    render(<UserCard name="Alice" isActive={false} />);
    expect(screen.getByText("Inactive")).toBeInTheDocument();
  });
});
