const assert = require("node:assert/strict");
const { test } = require("node:test");
const { people, send } = require("../testing/shop");

test("a product goes into the cart", async () => {
  const answer = await send("POST", "/cart/items", { as: people.mia, body: { productId: "p1", quantity: 2 } });
  assert.equal(answer.status, 201);
  assert.deepEqual(answer.body, { success: true, data: { items: 1 } });
});
