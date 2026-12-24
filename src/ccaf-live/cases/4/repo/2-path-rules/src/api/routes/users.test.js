const express = require("express");
const request = require("supertest");

jest.mock("../../models/User", () => ({ findAll: jest.fn() }));
const User = require("../../models/User");
const app = express().use("/users", require("./users"));

beforeEach(() => jest.clearAllMocks());

describe("GET /users", () => {
  test("answers 200 with a list of users", async () => {
    User.findAll.mockResolvedValue([{ id: 7, name: "Alice" }]);
    const res = await request(app).get("/users");
    expect(res.status).toBe(200);
    expect(res.body).toEqual([{ id: 7, name: "Alice" }]);
  });

  test("answers 400 when limit is not a number", async () => {
    const res = await request(app).get("/users?limit=abc");
    expect(res.status).toBe(400);
    expect(res.body).toHaveProperty("error");
    expect(User.findAll).not.toHaveBeenCalled();
  });

  test("answers 500 when the database fails", async () => {
    User.findAll.mockRejectedValue(new Error("no connection"));
    const res = await request(app).get("/users");
    expect(res.status).toBe(500);
  });
});
