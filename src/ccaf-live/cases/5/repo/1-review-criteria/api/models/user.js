// A model checks its input: it keeps the fields it knows and throws when one is missing or wrong.
const db = require('../db');

exports.User = {
  async create(data) {
    const { name, email } = data ?? {};
    if (typeof name !== 'string' || !name.trim() || typeof email !== 'string' || !email.includes('@')) {
      throw Object.assign(new Error('A user needs a name and an email'), { status: 400 });
    }
    const { insertId } = await db.query('INSERT INTO users (name, email) VALUES (?, ?)', [name, email]);
    return { id: insertId, name, email };
  },
};
