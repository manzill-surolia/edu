const assert = require("node:assert/strict");
const { test } = require("node:test");
const { failure, people, send } = require("../testing/shop");
const Order = require("../models/order");
const User = require("../models/user");

for (const [url, model, call] of [["/users/u1", User, "findById"], ["/orders", Order, "find"]]) {
  test(`${url}: a crash is 500, and its message stays inside the shop`, async (t) => {
    t.mock.method(model, call, async () => { throw new Error("mongodb://shop-db:27017 refused"); });
    const answer = await send("GET", url, { as: people.mia });
    assert.equal(answer.status, 500);
    assert.deepEqual(answer.body, failure("INTERNAL", "Something went wrong"));
  });
}
