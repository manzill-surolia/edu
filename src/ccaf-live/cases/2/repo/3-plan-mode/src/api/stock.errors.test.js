const assert = require("node:assert/strict");
const { test } = require("node:test");
const { failure, people, send } = require("../testing/shop");

test("a customer can't set the stock: 403 in the shop's format", async () => {
  const answer = await send("PATCH", "/products/p2/stock", { as: people.mia, body: { stock: 12 } });
  assert.equal(answer.status, 403);
  assert.deepEqual(answer.body, failure("FORBIDDEN", "Only for the shop's staff"));
});
