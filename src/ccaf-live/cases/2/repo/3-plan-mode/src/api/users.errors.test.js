const assert = require("node:assert/strict");
const { test } = require("node:test");
const { failure, people, send } = require("../testing/shop");

test("an account that is gone is 404 in the shop's format", async () => {
  const answer = await send("GET", "/users/u9", { as: people.gone });
  assert.equal(answer.status, 404);
  assert.deepEqual(answer.body, failure("NOT_FOUND", "No such user"));
});

test("somebody else's profile is 403", async () => {
  const answer = await send("PATCH", "/users/u2", { as: people.mia, body: { name: "Mia" } });
  assert.equal(answer.status, 403);
  assert.deepEqual(answer.body, failure("FORBIDDEN", "This is not your profile"));
});
