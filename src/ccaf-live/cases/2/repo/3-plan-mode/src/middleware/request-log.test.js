const assert = require("node:assert/strict");
const { test } = require("node:test");
const { people, send } = require("../testing/shop");
const logger = require("../lib/logger");

test("every request leaves one line in the log", async (t) => {
  const info = t.mock.method(logger, "info");
  await send("GET", "/users/u1", { as: people.mia });
  await send("GET", "/products/p9");
  assert.deepEqual(info.mock.calls.map((call) => call.arguments[1]), [
    { method: "GET", url: "/users/u1", status: 200 },
    { method: "GET", url: "/products/p9", status: 404 },
  ]);
});
