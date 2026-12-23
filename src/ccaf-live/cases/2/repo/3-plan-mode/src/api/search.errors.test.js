const assert = require("node:assert/strict");
const { test } = require("node:test");
const { failure, send } = require("../testing/shop");

// SHOP-142: this should be 400. Until then the test holds what the shop does today.
test("a search without words is 500, and says nothing about the code", async () => {
  const answer = await send("GET", "/search");
  assert.equal(answer.status, 500);
  assert.deepEqual(answer.body, failure("INTERNAL", "Something went wrong"));
});
