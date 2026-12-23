const assert = require("node:assert/strict");
const { test } = require("node:test");
const { failure, people, send } = require("../testing/shop");

test("a body that is not JSON is 400 on every kind of route", async () => {
  for (const [method, url] of [["PATCH", "/users/u1"], ["POST", "/cart/items"]]) {
    const answer = await send(method, url, { as: people.mia, raw: "{ not json" });
    assert.equal(answer.status, 400);
    assert.deepEqual(answer.body, failure("BAD_REQUEST", "The request can't be read"));
  }
});
