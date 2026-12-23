const assert = require("node:assert/strict");
const { test } = require("node:test");
const { failure, people, send } = require("../testing/shop");

test("somebody else's order is 404 in the shop's format", async () => {
  const answer = await send("GET", "/orders/o1", { as: people.omar });
  assert.equal(answer.status, 404);
  assert.deepEqual(answer.body, failure("NOT_FOUND", "No such order"));
});
