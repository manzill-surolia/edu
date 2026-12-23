---
paths: ["src/api/**"]
---
# API standards

- Check the body of a request before the first query. Bad input gets a 400.
- Answer with `{ data }` or with `{ error }`, never with both.
- Pass values to a query as parameters. Never put them into the SQL text.
