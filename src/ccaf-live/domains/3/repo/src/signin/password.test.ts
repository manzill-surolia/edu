import { passwordProblems } from "./password";

test("a long password that nobody guesses is fine", () => {
  expect(passwordProblems("seven grey herons", "sam@example.com")).toEqual([]);
});

test("every problem is named", () => {
  expect(passwordProblems("Sam-book", "sam@example.com")).toEqual([
    "Use 12 characters or more.",
    "Don't use your email address in it.",
  ]);
});
