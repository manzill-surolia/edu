# src · The shop's API, on Express

A made-up web shop: sign-up, profiles, orders, a cart, products, search and stock. It is a real Node.js app with 42 tests
of its own. The Python run only reads it. `package.json` is in the folder above.

| Folder or file | What is in it |
| --- | --- |
| `api/` | 8 route files with 12 routes. Beside each one a test, and a test of its error answers |
| `middleware/` | `authenticate.js`, `require-admin.js`, `cors.js`, `request-log.js`, `error-handler.js`: code that many routes share |
| `db/` | `connection.js` opens and closes MongoDB, `ready.js` answers 503 while it is away |
| `models/` | Users, orders and products (Mongoose) |
| `lib/` | `app-error.js`, `logger.js`, `passwords.js` |
| `flows/` | 5 tests that go through several routes, such as search, cart, pay |
| `testing/` | `shop.js` starts the shop for a test and puts data in memory in place of MongoDB |
| `app.js`, `server.js` | The first brings everything together, the second starts and stops it |

One error, from a route to the customer:

```
api/users.js: throw notFound(...) -> catch -> next(err) -> middleware/error-handler.js
                                                            -> { success: false, error: { code, message } }
```

`users.js` never names `error-handler.js`. Who looks at this one file sees only `next(err)`.

Two faults are here on purpose, for the requests in `demo/requests.json`: `PATCH /users/:id` saves an empty name, and
`GET /search` without `q` is a 500.

**Remember:** the parts that all routes share are the hard part of a migration. Look at them first.
