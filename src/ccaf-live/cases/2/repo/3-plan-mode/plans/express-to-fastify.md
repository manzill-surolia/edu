<!--
C2.3 · The approved plan as a file: from Express to Fastify in four phases
What it is for: a new session doesn't know what an earlier one decided. It reads this file and does the next phase:
  claude --permission-mode acceptEdits "Do phase 2 of @plans/express-to-fastify.md"
Where it comes from: python -m session.plan_file prints demo/plan-2.json as Markdown; a test compares the two.
Parts: the decisions, four phases with their files and tests, how a route moves, what must stay the same.
-->

# Plan: from Express to Fastify

**Approach: replace.** A wrapper would keep Express for good: two frameworks to update, and one error handler that only Express calls.

## Decisions

1. One server. It is Fastify from phase 1 on. What hasn't moved yet stays on the old Express app behind it, through @fastify/express, until phase 4.
2. error-handler.js and authenticate.js get a second entrance for Fastify. One function in each file decides, so both frameworks give the same answer.
3. On a stop, Fastify finishes the open requests. Then its onClose hook closes the database. A new start connects again.
4. The tests call the shop over HTTP, so they stay as they are and compare old and new. Only testing/shop.js changes: it starts the server.
5. Fastify answers only its own computer unless host is set. In Docker that would be nobody, so server.js sets 0.0.0.0.

## Phases

After each phase: `npm test`. All tests pass, not only the ones named here. Then commit, then the next phase.

### Phase 1: Sign-in and profiles, with the shared parts they need

- Change: `package.json`, `src/app.js`, `src/server.js`, `src/testing/shop.js`, `src/middleware/error-handler.js`, `src/middleware/authenticate.js`, `src/api/auth.js`, `src/api/users.js`
- Must pass: `src/api/auth.test.js`, `src/api/auth.errors.test.js`, `src/api/users.test.js`, `src/api/users.errors.test.js`, `src/middleware/authenticate.test.js`, `src/middleware/error-handler.test.js`, `src/app.test.js`, `src/server.test.js`, `src/flows/expired-token.test.js`, `src/flows/sign-up-then-login.test.js`, `src/flows/unreadable-body.test.js`

### Phase 2: Orders and products

- Change: `src/app.js`, `src/middleware/require-admin.js`, `src/api/orders.js`, `src/api/cart.js`, `src/api/checkout.js`, `src/api/products.js`, `src/api/search.js`, `src/api/stock.js`
- Must pass: `src/api/orders.test.js`, `src/api/orders.errors.test.js`, `src/api/cart.test.js`, `src/api/cart.errors.test.js`, `src/api/checkout.test.js`, `src/api/checkout.errors.test.js`, `src/api/products.test.js`, `src/api/products.errors.test.js`, `src/api/search.test.js`, `src/api/search.errors.test.js`, `src/api/stock.test.js`, `src/api/stock.errors.test.js`, `src/middleware/require-admin.test.js`, `src/app.test.js`, `src/flows/buy-one-item.test.js`, `src/flows/staff-adds-and-restocks.test.js`

### Phase 3: What runs for every request

- Change: `package.json`, `src/app.js`, `src/middleware/cors.js`, `src/middleware/request-log.js`, `src/db/ready.js`
- Must pass: `src/middleware/cors.test.js`, `src/middleware/request-log.test.js`, `src/db/ready.test.js`, `src/app.test.js`

### Phase 4: Take Express out

- Change: `package.json`, `src/app.js`, `src/middleware/authenticate.js`, `src/middleware/error-handler.js`
- Must pass: `src/middleware/authenticate.test.js`, `src/middleware/error-handler.test.js`, `src/app.test.js`

## How a route moves

Before (Express):

```js
router.get("/users/:id", authenticate, async (req, res, next) => {
  try {
    const { name, email } = await ownProfile(req);
    res.json({ success: true, data: { name, email } });
  } catch (err) {
    next(err);
  }
});
```

After (Fastify):

```js
server.get("/users/:id", { preHandler: authenticate.forFastify }, async (request) => {
  const { name, email } = await ownProfile(request);
  return { success: true, data: { name, email } };
});
```

What a route throws goes to the shared error handler, so a route has no `try` and no `next` any more.

## What must stay the same

| Route | Who may call it | File |
| --- | --- | --- |
| `POST /sign-up` | anyone | `src/api/auth.js` |
| `POST /login` | anyone | `src/api/auth.js` |
| `POST /cart/items` | signed-in customers | `src/api/cart.js` |
| `POST /checkout` | signed-in customers | `src/api/checkout.js` |
| `GET /orders` | signed-in customers | `src/api/orders.js` |
| `GET /orders/:id` | signed-in customers | `src/api/orders.js` |
| `GET /products/:id` | anyone | `src/api/products.js` |
| `POST /products` | staff | `src/api/products.js` |
| `GET /search` | anyone | `src/api/search.js` |
| `PATCH /products/:id/stock` | staff | `src/api/stock.js` |
| `GET /users/:id` | signed-in customers | `src/api/users.js` |
| `PATCH /users/:id` | signed-in customers | `src/api/users.js` |

On an error every route answers `{ success: false, error: { code, message } }`, on Express and on Fastify.
