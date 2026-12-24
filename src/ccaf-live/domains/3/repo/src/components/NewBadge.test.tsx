import "@testing-library/jest-dom";
import { render, screen } from "@testing-library/react";
import { NewBadge } from "./NewBadge";

test.each([
  [new Date(2026, 1, 20), true],
  [new Date(2026, 0, 20), false],
])("a book from %s is new: %s", (published, isNew) => {
  render(<NewBadge published={published} today={new Date(2026, 2, 9)} />);

  expect(screen.queryAllByText("New")).toHaveLength(isNew ? 1 : 0);
});
