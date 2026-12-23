const assert = require("node:assert/strict");
const { test } = require("node:test");
const { failure, people, send } = require("../testing/shop");

test("an empty cart is 400 in the shop's format", async () => {
  const answer = await send("POST", "/checkout", { as: people.omar });
  assert.equal(answer.status, 400);
  assert.deepEqual(answer.body, failure("BAD_REQUEST", "The cart is empty"));
});
