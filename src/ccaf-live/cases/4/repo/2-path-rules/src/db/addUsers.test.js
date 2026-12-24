const sequelize = require("./connection");
const User = require("../models/User");
const addUsers = require("./addUsers");

beforeEach(() => sequelize.sync({ force: true })); // an empty database for every test

describe("addUsers", () => {
  test("adds everybody on the list", async () => {
    await addUsers([
      { name: "Alice", email: "alice@example.com" },
      { name: "Ben", email: "ben@example.com" },
    ]);
    expect(await User.count()).toBe(2);
  });

  test("adds nobody when one email is there twice", async () => {
    const twice = [
      { name: "Alice", email: "alice@example.com" },
      { name: "Al", email: "alice@example.com" },
    ];
    await expect(addUsers(twice)).rejects.toThrow();
    expect(await User.count()).toBe(0);
  });
});
