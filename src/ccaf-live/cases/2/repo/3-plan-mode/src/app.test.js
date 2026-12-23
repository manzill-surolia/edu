const assert = require("node:assert/strict");
const { test } = require("node:test");
const { failure, send } = require("./testing/shop");

test("an unknown address is 404 in the shop's format", async () => {
  const answer = await send("GET", "/nothing-here");
  assert.equal(answer.status, 404);
  assert.deepEqual(answer.body, failure("NOT_FOUND", "No such address"));
});
