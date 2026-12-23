const assert = require("node:assert/strict");
const { test } = require("node:test");
const { failure, people, send, tokenFor } = require("../testing/shop");

test("an old token is 401 on every kind of route", async () => {
  const token = tokenFor(people.mia, -10);
  for (const [method, url] of [["GET", "/users/u1"], ["GET", "/orders"]]) {
    const answer = await send(method, url, { token });
    assert.equal(answer.status, 401);
    assert.deepEqual(answer.body, failure("UNAUTHORIZED", "Sign in first"));
  }
});
