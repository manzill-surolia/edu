# pull_request · Pull request 87

"Customers can sign in and cancel a booking." `change.diff` is what `git diff` prints for it, and `src/` is the app with
the change in it. `python -m ci.diff_lines pull_request/change.diff` prints what Claude gets:

```text
@@ -1,5 +1,22 @@
    1  // Customers of the bike workshop sign in and out. ...
    2 +const bcrypt = require("bcrypt");
    3 +const db = require("../lib/db");
```

| Line | What is wrong there | In the diff? |
| --- | --- | --- |
| `src/api/auth.js:10` | The email goes into the SQL text | yes |
| `src/api/bookings.js:13` | A query for every booking | yes |
| `src/api/bookings.js:24` | An unknown booking gives a 500, not a 404 | yes |
| `src/lib/db.js:6` | The database's certificate isn't checked. An older line, but password hashes come this way now | no |

**Remember:** an inline comment needs a line of the diff. The first number is that line in the new file.
