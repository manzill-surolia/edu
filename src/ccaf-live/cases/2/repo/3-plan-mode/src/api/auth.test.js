const assert = require("node:assert/strict");
const { test } = require("node:test");
const { people, send } = require("../testing/shop");

test("a new customer signs up and gets a token", async () => {
  const body = { name: "Lea", email: "lea@example.com", password: "red-table" };
  const answer = await send("POST", "/sign-up", { body });
  assert.equal(answer.status, 201);
  assert.ok(answer.body.data.token);
});

test("the right password logs a customer in", async () => {
  const answer = await send("POST", "/login", { body: { email: people.mia.email, password: "blue-kettle" } });
  assert.equal(answer.status, 200);
  assert.ok(answer.body.data.token);
});
