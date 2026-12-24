const express = require("express");
const request = require("supertest");
const requireUser = require("./requireUser");

function appFor(session) {
  const app = express();
  app.use((req, res, next) => {
    req.session = session;
    next();
  });
  return app.get("/private", requireUser, (req, res) => res.json({ ok: true }));
}

describe("requireUser", () => {
  test("lets a signed-in user through", async () => {
    const res = await request(appFor({ userId: 7 })).get("/private");
    expect(res.status).toBe(200);
  });

  test("answers 401 to anybody else", async () => {
    const res = await request(appFor({})).get("/private");
    expect(res.status).toBe(401);
    expect(res.body).toEqual({ error: "sign in first" });
  });
});
