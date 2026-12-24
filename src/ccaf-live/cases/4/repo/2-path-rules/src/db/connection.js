const { Sequelize } = require("sequelize");

const url = process.env.DATABASE_URL;

// The app sets DATABASE_URL. Without it, as in the tests, you get an empty SQLite database in memory.
module.exports = url
  ? new Sequelize(url, { logging: false })
  : new Sequelize({ dialect: "sqlite", storage: ":memory:", logging: false });
