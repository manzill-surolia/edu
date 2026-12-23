const assert = require("node:assert/strict");
const { test } = require("node:test");
const { people, send } = require("../testing/shop");

test("the shop's staff sets the stock", async () => {
  const answer = await send("PATCH", "/products/p2/stock", { as: people.omar, body: { stock: 12 } });
  assert.equal(answer.status, 200);
  assert.deepEqual(answer.body, { success: true, data: { stock: 12 } });
});
