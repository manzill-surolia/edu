const express = require("express");
const request = require("supertest");

jest.mock("../db/connection", () => ({ authenticate: jest.fn() }));
const sequelize = require("../db/connection");
const app = express().use("/health", require("./health"));

beforeEach(() => jest.clearAllMocks());

describe("GET /health", () => {
  test("answers 200 while the database answers", async () => {
    sequelize.authenticate.mockResolvedValue();
    const res = await request(app).get("/health");
    expect(res.status).toBe(200);
    expect(res.body).toEqual({ status: "ok" });
  });

  test("answers 503 when it doesn't", async () => {
    sequelize.authenticate.mockRejectedValue(new Error("no connection"));
    const res = await request(app).get("/health");
    expect(res.status).toBe(503);
  });
});
