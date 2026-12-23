var mysql = require("mysql");

module.exports = mysql.createPool(process.env.LEGACY_DATABASE_URL);
