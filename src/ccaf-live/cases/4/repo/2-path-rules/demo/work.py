"""The files that checks/which_rules.py pretends Claude works on."""

# Step 2 of the run: with one CLAUDE.md, two sets say the opposite about this file.
MODEL_TEST = "src/models/User.test.js"

# For Step 4: one session that starts in the frontend and goes on to a model.
TWO_AREAS = ["src/components/Button.test.tsx", "src/models/User.test.js"]

# For Step 5: a developer asks for the tests of a new component. The test file doesn't exist yet.
NEW_TEST = "src/components/Card.test.tsx"

# For Step 6: two tests that somebody may add next month.
NEXT_MONTH = ["src/pages/settings/Plan.test.tsx", "src/jobs/cleanUp.test.js"]

# For Step 7: one test file per area, to measure what each brings in.
ONE_PER_AREA = {
    "a frontend test": ["src/components/Button.test.tsx"],
    "an API test": ["src/api/routes/users.test.js"],
    "a database test": ["src/models/User.test.js"],
}
