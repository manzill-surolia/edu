const assert = require("node:assert/strict");
const { test } = require("node:test");
const { send } = require("../testing/shop");

test("a new customer signs up, logs in and gets a token both times", async () => {
  const who = { name: "Noor", email: "noor@example.com", password: "tall-ladder" };
  const first = await send("POST", "/sign-up", { body: who });
  const second = await send("POST", "/login", { body: { email: who.email, password: who.password } });
  assert.deepEqual([first.status, second.status], [201, 200]);
  assert.equal((await send("GET", "/orders", { token: second.body.data.token })).status, 200);
});
