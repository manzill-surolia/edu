"""For rules/move_to_rules.py: Tomas moves the parts of the long CLAUDE.md into rules, and some of his patterns are wrong."""

WHO = "Tomas"
OPENED = [
    "src/components/BuyButton.test.tsx",
    "src/api/handlers/create_order.py",
    "src/database/orders.py",
    "infra/database/main.tf",
]

# Files that somebody will write next month. A pattern that fits only the folders of today misses them.
LATER = [
    "src/gift-cards/GiftCard.tsx",
    "src/gift-cards/GiftCard.test.tsx",
    "src/api/refunds/refund.py",
    "infra/cdn/main.tf",
]

# The parts in the order in which they move, with the patterns that Tomas tries before the right one.
FIRST_TRIES = {
    ".claude/rules/react-components.md": [],
    ".claude/rules/react-testing.md": [["src/{checkout,components,orders,shared,signin}/**/*.test.*"]],
    ".claude/rules/api-handlers.md": [["src/api/*.py"], ["src/**/*.py"]],
    ".claude/rules/database-queries.md": [],
    ".claude/rules/terraform.md": [],
}

# Somebody wants an exception for one folder, and thinks that the narrower pattern wins.
TOPIC, FORM_TEST = "test id", "src/checkout/AddressForm.test.tsx"
DRAFT = {".claude/rules/checkout-testing.md": """\
---
paths:
  - "src/checkout/*.test.tsx"
---
- Find the fields of a form by test id.
"""}
