const assert = require("node:assert/strict");
const { test } = require("node:test");
const { connection, failure, people, send } = require("../testing/shop");

for (const url of ["/users/u1", "/products/p1"]) {
  test(`${url} is 503 while the database is away`, async (t) => {
    t.mock.method(connection, "isReady", () => false);
    const answer = await send("GET", url, { as: people.mia });
    assert.equal(answer.status, 503);
    assert.deepEqual(answer.body, failure("NOT_READY", "Try again in a moment"));
  });
}
