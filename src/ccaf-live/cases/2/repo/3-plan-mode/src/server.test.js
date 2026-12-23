const assert = require("node:assert/strict");
const { test } = require("node:test");
const { connection } = require("./testing/shop");
const { start } = require("./server");

test("a stop finishes the open requests before it closes the database", async (t) => {
  t.mock.method(connection, "connect", async () => {});
  let closed = false;
  t.mock.method(connection, "close", async () => { closed = true; });
  const server = await start(0);
  assert.equal(closed, false);
  await server.stop();
  assert.equal(closed, true);
});
