"""For planning/start_a_ticket.py: the TypeScript that the scripted Claude writes for QB-251, QB-252 and QB-253.

The shop's own tests ran once with each of these texts. planning/README.md says what they answered."""

PAYMENT = "src/checkout/payment/"

# QB-252 without a plan. This file is fine when you read it alone.
CARD_ALONE = """\
export interface Card {
  ok: boolean;
  type: "amex" | "other";
}

/** Has the number of a bank card 13 to 19 digits, and is it an American Express card? */
export function checkCard(number: string): Card {
  return { ok: /^\\d{13,19}$/.test(number), type: /^3[47]/.test(number) ? "amex" : "other" };
}
"""

# QB-252 after the plan: each check gives its result back, and PaymentForm.tsx passes it on.
AFTER_THE_PLAN = {
    PAYMENT + "card.ts": CARD_ALONE,
    PAYMENT + "postcode.ts": """\
/** Is the postcode fine? It may be empty, unless this customer needs one. */
export function checkPostcode(postcode: string, needed: boolean): boolean {
  return /^\\d{5}$/.test(postcode) || (postcode === "" && !needed);
}
""",
    PAYMENT + "gift-card.ts": """\
/** What is left to pay after the gift card. */
export function openCents(totalCents: number, giftCardCents: number): number {
  return Math.max(0, totalCents - giftCardCents);
}
""",
    PAYMENT + "problem.ts": """\
/** What the customer has to correct. An empty text means that the payment can go on. */
export function problem(cardOk: boolean, postcodeOk: boolean): string {
  if (!cardOk) {
    return "Please check the number of your card.";
  }
  return postcodeOk ? "" : "Please give us the five digits of your postcode.";
}
""",
    PAYMENT + "card.test.ts": """\
import { checkCard } from "./card";

test.each([
  ["4111111111111111", { ok: true, type: "other" }],
  ["371449635398431", { ok: true, type: "amex" }],
  ["4111", { ok: false, type: "other" }],
])("%s", (number, card) => {
  expect(checkCard(number)).toEqual(card);
});
""",
    PAYMENT + "postcode.test.ts": """\
import { checkPostcode } from "./postcode";

test("an empty postcode is fine until a customer needs one", () => {
  expect(checkPostcode("", false)).toBe(true);
  expect(checkPostcode("", true)).toBe(false);
  expect(checkPostcode("", false)).toBe(true); // the customer before leaves nothing behind
});

test("a postcode has five digits", () => {
  expect(checkPostcode("70173", true)).toBe(true);
  expect(checkPostcode("7017", false)).toBe(false);
});
""",
    PAYMENT + "gift-card.test.ts": """\
import { openCents } from "./gift-card";

test("a gift card pays a part or all, and never more", () => {
  expect(openCents(2400, 1000)).toBe(1400);
  expect(openCents(2400, 5000)).toBe(0);
});
""",
    PAYMENT + "problem.test.ts": """\
import { problem } from "./problem";

test("the card comes first, then the postcode", () => {
  expect(problem(false, false)).toBe("Please check the number of your card.");
  expect(problem(true, false)).toBe("Please give us the five digits of your postcode.");
  expect(problem(true, true)).toBe("");
});
""",
}

# The edits in PaymentForm.tsx: (old, new)
FORM_EDITS = [
    ('import { takeGiftCard } from "./gift-card";', 'import { openCents } from "./gift-card";'),
    ('import { state } from "./state";\n', ""),
    ("The order of the checks matters: each one uses what the one before has written into `state`.",
     "Each check gives back its result, and what one needs from another is passed on here."),
    ("""\
    state.openCents = totalCents;
    checkCard(card);
    checkPostcode(postcode);
    takeGiftCard(giftCardCents);
    setMessage(problem());
    if (!problem()) {
""", """\
    const { ok, type } = checkCard(card);
    const noCardNeeded = openCents(totalCents, giftCardCents) === 0;
    const postcodeOk = checkPostcode(postcode, ok && type === "amex" && !noCardNeeded);
    const text = problem(ok || noCardNeeded, postcodeOk);
    setMessage(text);
    if (!text) {
"""),
]

# QB-251: one line in one function, and the test for it.
DAY_FIX = ("export function deliveryText(day: string): string {\n",
           'export function deliveryText(day: string): string {\n  if (!day) return "As soon as possible";\n')
DAY_TEST = """
test("a customer who doesn't mind gets it as soon as possible", () => {
  const onDone = jest.fn();
  render(<DeliveryDay onDone={onDone} />);

  fireEvent.click(screen.getByRole("button", { name: "Go on to payment" }));

  expect(onDone).toHaveBeenCalledWith("As soon as possible");
});
"""

# QB-253, step 1: the two functions keep their names and their results. date-fns writes a pattern in another way.
DATES = """\
import { addDays, format } from "date-fns";

/** How the shop writes a day: "9 March 2026". */
export function dayText(day: Date): string {
  return format(day, "d MMMM yyyy");
}

/** The same time of the day, a number of days later. */
export function daysLater(day: Date, days: number): Date {
  return addDays(day, days);
}
"""
