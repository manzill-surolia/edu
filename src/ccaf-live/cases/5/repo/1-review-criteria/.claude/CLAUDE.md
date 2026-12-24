<!--
The review standards: what a review reports and what it leaves out.
  - For: replacing "check for potential bugs" with categories and code.
  - Loaded by: Claude Code, when a developer starts it here.
  - The CI job and evals/compare.py run --bare, which skips this file:
    review/standards.py passes the text in, with CONVENTIONS.md and
    without the notes for people.
  - Parts: report, depends on the place, never report, severity levels,
    a last check.
  - The ### names are used in code: a category is one of the schema's,
    a pattern one of evals/history.json's.
-->
# Code review standards

Report a finding only if it fits a category under "Always report" and no pattern in the two parts after it.

<!-- Step 2: Update CLAUDE.md with explicit category definitions + code examples.

"Check for potential bugs" leaves Claude to guess where a bug starts, so it reports anything that might go wrong one day. A category with a one-sentence definition and a BUG line next to an OK line, such as request data inside the SQL text next to the same query with a parameter, gives every finding a clear yes or no.

Good practice: Define each review category in one sentence with a BUG line next to an OK line, so Claude can give every finding a clear yes or no.
Bad practice: A vague prompt like OLD_PROMPT ("bugs, errors, and potential issues") makes Claude report anything that might go wrong one day.

So each rule is a ### name under "Always report", "Depends on the place" or "Never report", with a sentence and a code example, and for_claude(path) in review/standards.py turns this file into the text that every review gets.
-->
<!-- Only these categories are reported: each ### name below is one of the category names in .claude/schemas/review-output.json. -->
## Always report

### security_vulnerability

Request data reaches SQL text, HTML or a redirect unchanged, or a page that needs a login has no check for it.

```javascript
db.query(`DELETE FROM carts WHERE id = ${req.params.id}`);   // BUG: request data inside the SQL text
db.query('DELETE FROM carts WHERE id = ?', [req.params.id]); // OK: a parameter
```

### unhandled_exception

An error that nothing catches, so the process stops or work is lost. There is no error middleware in `jobs/`.

```javascript
for (const file of files) prices.push(JSON.parse(fs.readFileSync(file))); // BUG in jobs/: one bad file ends the job
```

### race_condition

The result depends on which of two things finishes first.

```javascript
loadRates().then((r) => { rates = r; }); // BUG: the next line can run before the rates are there
convert(total, rates);
```

### type_error

A value is used as a type it isn't. A number in `req.query` or `req.params` arrives as text.

```javascript
const next = req.query.page + 1;         // BUG: '2' + 1 is '21'
const next = Number(req.query.page) + 1; // OK
```

### logic_error

You can name an input that gives a wrong result.

```javascript
if (stock > 1) sell(item); // BUG: with a stock of 1, the last one can't be sold
```

### inconsistent_pattern

The change breaks a convention listed below, and you can say what goes wrong because of it.

```javascript
try { await Product.create(req.body); }
catch (err) { console.log(err); } // BUG: the caller gets no answer, and the error middleware never sees the error
```

## Depends on the place

### express_middleware

No try/catch around an `await`. In a route handler, leave it out: the error middleware catches it. In `jobs/`, or for a
promise without `await`, report it.

```javascript
app.post('/api/products', async (req, res) => {
  res.json(await Product.create(req.body)); // OK in api/routes/
});
```

### model_checks_input

A route that passes `req.body` to a model without a check of its own. Leave it out: the model checks it. Report it when
the data goes anywhere else.

```javascript
await Product.create(req.body);     // OK: the model keeps the fields it knows and checks them
Object.assign(settings, req.body);  // BUG: no model, so the caller sets any field
```

### staff_check_in_app

A route under `/api` without a login check of its own. Leave it out: `api/app.js` checks it for all of them.

```javascript
app.delete('/api/products/:id', handler); // OK: requireStaff runs first
```

### untyped_parameters

Function parameters without a type. Leave it out in `.js` files, report it as `type_error` in `.ts` files.

```javascript
function shipping(weight, country) { } // OK in a .js file
```

### commented_out_code

Leave it out up to 5 lines. Report a longer block as `inconsistent_pattern`.

```javascript
// const old = await Product.all(); // OK: one line
```

## Never report

### style

Formatting, names, single-letter variables, unused imports, missing or unclear comments. The linter has these.

```javascript
const n = items.map((x) => x.id) // OK: short names, no semicolon
```

## Severity

- CRITICAL: the system goes down, data is lost or an outsider gets access.
  `res.redirect(req.query.url); // sends the visitor to any address`
- HIGH: a function gives a wrong result or stops.
  `prices.find((p) => p.id === req.params.id); // a number is never === a string`
- MEDIUM: it works, but breaks a convention below.
  `catch (err) { console.log(err); } // the other routes leave errors to the middleware`

## Before you report

- Name the input or the event that makes it fail, and what goes wrong then. If you can't, leave it out.
- If a convention below describes the pattern, leave it out.
- An empty list is a good review. Don't look for something to say.

@../CONVENTIONS.md
