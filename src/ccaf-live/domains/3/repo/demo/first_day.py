"""For memory/who_gets_what.py: who starts Claude Code, and the files that Claude opens in each session."""

SENIOR, NEW = "nadia", "sam"  # Sam started today. His new laptop has no ~/.claude/CLAUDE.md

A_TEST = "src/components/BuyButton.test.tsx"
OPENED = [
    A_TEST,
    "src/checkout/AddressForm.test.tsx",  # the same kind of file in another folder
    "src/api/handlers/create_order.py",
    "src/api/webhooks/stock.py",  # a newer folder of the API
    "src/database/orders.py",
]
