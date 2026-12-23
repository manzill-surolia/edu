const assert = require("node:assert/strict");
const { test } = require("node:test");
const { failure, send } = require("../testing/shop");

for (const [method, url] of [["GET", "/users/u1"], ["GET", "/orders"], ["POST", "/checkout"], ["POST", "/products"]]) {
  test(`${method} ${url} without a token is 401 in the shop's format`, async () => {
    const answer = await send(method, url);
    assert.equal(answer.status, 401);
    assert.deepEqual(answer.body, failure("UNAUTHORIZED", "Sign in first"));
  });
}
