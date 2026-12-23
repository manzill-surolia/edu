const assert = require("node:assert/strict");
const { test } = require("node:test");
const { failure, people, send } = require("../testing/shop");

test("a wrong password is 401 in the shop's format", async () => {
  const answer = await send("POST", "/login", { body: { email: people.mia.email, password: "guess" } });
  assert.equal(answer.status, 401);
  assert.deepEqual(answer.body, failure("UNAUTHORIZED", "Wrong email or password"));
});

test("a sign-up without a password is 400", async () => {
  const answer = await send("POST", "/sign-up", { body: { name: "Lea" } });
  assert.equal(answer.status, 400);
  assert.deepEqual(answer.body, failure("BAD_REQUEST", "Name, email and password are needed"));
});
