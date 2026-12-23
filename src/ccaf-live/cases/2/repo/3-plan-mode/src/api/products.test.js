const assert = require("node:assert/strict");
const { test } = require("node:test");
const { people, send } = require("../testing/shop");

test("anybody can see a product", async () => {
  const answer = await send("GET", "/products/p1");
  assert.equal(answer.status, 200);
  assert.equal(answer.body.data.price, 30);
});

test("the shop's staff adds a product", async () => {
  const answer = await send("POST", "/products", { as: people.omar, body: { name: "Chair", price: 80 } });
  assert.equal(answer.status, 201);
});
