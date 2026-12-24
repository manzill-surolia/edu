# checks · Which test conventions are in a session?

| File | Exam page | What it does |
| --- | --- | --- |
| `which_rules.py` | C4.2 | The program: the old `CLAUDE.md`, then the three rules, for the same eight test files |
| `rule_loader.py` | C4.2 | What Claude Code loads at the start of a session, and what a `Read`, `Write` or `Edit` brings in |
| `coverage.py` | C4.2 | Does every test file get one rule, and the right one? Finds gaps, overlaps and patterns that match nothing |

```
Session(...)            CLAUDE.md, and rules without `paths`
   |
   |  use("Read", "src/models/User.test.js")
   v
rules_for(...)          compares the path with every pattern
   |
   |  testing-database.md matches
   v
session.context         CLAUDE.md + testing-database.md
```

`coverage.py` needs a second opinion on what a test file is, or it would only repeat the patterns. It looks into the file:

| The test file uses | It is a test of |
| --- | --- |
| `@testing-library/react` | the frontend |
| `supertest` | the API |
| `sequelize.sync(` | the database |

So it also finds a test that was written in the style of another area.

**Remember:** a pattern that is wrong gives no error in Claude Code. Let a check compare the patterns with your files.
