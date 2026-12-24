// The database: execute() sends the values apart from the SQL text, so a value can't change the query.
const mysql = require('mysql2/promise');

const pool = mysql.createPool(process.env.DATABASE_URL);
exports.query = async (sql, values) => (await pool.execute(sql, values))[0];
