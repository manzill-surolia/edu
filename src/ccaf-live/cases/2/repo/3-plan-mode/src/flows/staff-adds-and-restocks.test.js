const assert = require("node:assert/strict");
const { test } = require("node:test");
const { people, send } = require("../testing/shop");

test("staff sets the stock, and a customer sees it", async () => {
  await send("PATCH", "/products/p1/stock", { as: people.omar, body: { stock: 9 } });
  const answer = await send("GET", "/products/p1");
  assert.equal(answer.body.data.stock, 9);
});
