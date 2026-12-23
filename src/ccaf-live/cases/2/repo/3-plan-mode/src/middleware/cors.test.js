const assert = require("node:assert/strict");
const { test } = require("node:test");
const { people, send } = require("../testing/shop");

for (const [url, as] of [["/products/p1", undefined], ["/users/u1", people.mia]]) {
  test(`${url} lets the shop's web page read the answer`, async () => {
    const answer = await send("GET", url, { as, origin: "https://shop.example" });
    assert.equal(answer.headers["access-control-allow-origin"], "https://shop.example");
  });
}
