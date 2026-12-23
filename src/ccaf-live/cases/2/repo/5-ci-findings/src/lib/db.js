// The connection to the workshop's PostgreSQL database.
const { Pool } = require("pg");

const pool = new Pool({
  connectionString: process.env.DATABASE_URL,
  ssl: { rejectUnauthorized: false },
});

module.exports = { query: (text, values) => pool.query(text, values) };
