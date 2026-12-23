const assert = require("node:assert/strict");
const { test } = require("node:test");
const { people, send } = require("../testing/shop");

test("a customer reads their own profile", async () => {
  const answer = await send("GET", "/users/u1", { as: people.mia });
  assert.equal(answer.status, 200);
  assert.deepEqual(answer.body, { success: true, data: { name: "Mia", email: "mia@example.com" } });
});

test("a customer changes their own name", async () => {
  const answer = await send("PATCH", "/users/u2", { as: people.omar, body: { name: "Omar K." } });
  assert.deepEqual(answer.body, { success: true, data: { name: "Omar K." } });
});
