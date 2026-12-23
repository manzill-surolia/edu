const assert = require("node:assert/strict");
const { test } = require("node:test");
const { people, send } = require("../testing/shop");

test("a customer finds a product, puts it into the cart and pays", async () => {
  const found = await send("GET", "/search?q=kettle");
  assert.deepEqual(found.body.data, ["Kettle"]);
  await send("POST", "/cart/items", { as: people.omar, body: { productId: "p1", quantity: 1 } });
  await send("POST", "/checkout", { as: people.omar });
  const orders = await send("GET", "/orders", { as: people.omar });
  assert.deepEqual(orders.body.data.map((order) => order.state), ["paid"]);
});
