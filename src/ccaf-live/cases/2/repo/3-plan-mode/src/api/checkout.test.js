const assert = require("node:assert/strict");
const { test } = require("node:test");
const { people, send } = require("../testing/shop");

test("a cart with a product can be paid", async () => {
  await send("POST", "/cart/items", { as: people.mia, body: { productId: "p1", quantity: 1 } });
  const answer = await send("POST", "/checkout", { as: people.mia });
  assert.equal(answer.status, 200);
  assert.deepEqual(answer.body, { success: true, data: { state: "paid" } });
});
