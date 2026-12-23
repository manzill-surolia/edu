const assert = require("node:assert/strict");
const { test } = require("node:test");
const { failure, people, send } = require("../testing/shop");

test("a quantity of 0 is 400 in the shop's format", async () => {
  const answer = await send("POST", "/cart/items", { as: people.mia, body: { productId: "p1", quantity: 0 } });
  assert.equal(answer.status, 400);
  assert.deepEqual(answer.body, failure("BAD_REQUEST", "The quantity must be 1 or more"));
});
