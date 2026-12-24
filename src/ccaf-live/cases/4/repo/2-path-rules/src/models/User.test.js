const sequelize = require("../db/connection");
const User = require("./User");

beforeEach(() => sequelize.sync({ force: true })); // an empty database for every test

describe("User", () => {
  test("needs an email", async () => {
    await expect(User.create({ name: "Alice" })).rejects.toThrow("email cannot be null");
  });

  test("refuses an address that is not an email", async () => {
    await expect(User.create({ name: "Alice", email: "alice" })).rejects.toThrow("Invalid email");
  });

  test("saves the email in small letters", async () => {
    const user = await User.create({ name: "Alice", email: " Alice@Example.com " });
    expect(user.email).toBe("alice@example.com");
  });
});
