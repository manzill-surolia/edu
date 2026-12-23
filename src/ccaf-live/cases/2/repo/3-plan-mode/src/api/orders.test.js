const assert = require("node:assert/strict");
const { test } = require("node:test");
const { people, send } = require("../testing/shop");

test("a customer sees their own orders", async () => {
  const answer = await send("GET", "/orders", { as: people.mia });
  assert.equal(answer.status, 200);
  assert.deepEqual(answer.body.data.map((order) => order.id), ["o1"]);
});

test("a customer opens one order", async () => {
  const answer = await send("GET", "/orders/o1", { as: people.mia });
  assert.equal(answer.body.data.state, "paid");
});
