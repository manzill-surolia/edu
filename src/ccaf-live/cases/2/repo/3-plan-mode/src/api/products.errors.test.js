const assert = require("node:assert/strict");
const { test } = require("node:test");
const { failure, people, send } = require("../testing/shop");

test("an unknown product is 404 in the shop's format", async () => {
  const answer = await send("GET", "/products/p9");
  assert.equal(answer.status, 404);
  assert.deepEqual(answer.body, failure("NOT_FOUND", "No such product"));
});

test("a price of 0 is 400", async () => {
  const answer = await send("POST", "/products", { as: people.omar, body: { name: "Chair", price: 0 } });
  assert.equal(answer.status, 400);
});
