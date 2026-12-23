const assert = require("node:assert/strict");
const { test } = require("node:test");
const { send } = require("../testing/shop");

test("search finds a product by a part of its name", async () => {
  const answer = await send("GET", "/search?q=lamp%20(");
  assert.equal(answer.status, 200);
  assert.deepEqual(answer.body.data, ["Lamp (green)"]);
});
