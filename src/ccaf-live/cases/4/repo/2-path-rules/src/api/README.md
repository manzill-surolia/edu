# api · The newer API code

| Folder | What is in it |
| --- | --- |
| `routes/` | `users.js`, which answers GET /users with a list, and `users.test.js`, its tests with a mock in place of the model |

The older API code is still in `src/routes/` and `src/middleware/`. That is why the API rule has three patterns.

**Remember:** old code rarely sits in one folder. List every place of an area in the `paths` of its rule.
