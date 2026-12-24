import { render, screen } from "@testing-library/react";
import { useUser } from "../hooks/useUser";
import { Profile } from "./Profile";

jest.mock("../hooks/useUser");
const loaded = jest.mocked(useUser);

describe("Profile", () => {
  test("greets the user by name", () => {
    loaded.mockReturnValue({ user: { id: 7, name: "Alice" }, failed: false });
    render(<Profile userId={7} />);
    expect(screen.getByRole("heading", { name: "Hello Alice" })).toBeInTheDocument();
  });

  test("tells the user when the profile can't be loaded", () => {
    loaded.mockReturnValue({ user: null, failed: true });
    render(<Profile userId={7} />);
    expect(screen.getByRole("alert")).toHaveTextContent("We can't show your profile right now.");
  });
});
