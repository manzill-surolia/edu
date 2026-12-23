const assert = require("node:assert/strict");
const { test } = require("node:test");
const { people, send } = require("../testing/shop");

test("a customer can't add a product, staff can", async () => {
  const body = { name: "Shelf", price: 60 };
  assert.equal((await send("POST", "/products", { as: people.mia, body })).status, 403);
  assert.equal((await send("POST", "/products", { as: people.omar, body })).status, 201);
});
