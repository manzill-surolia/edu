// A route as this team writes it: no try/catch, no login check. app.js does both for every route.
const db = require('../db');

module.exports = (app) => {
  app.get('/api/customers/:id', async (req, res) => {
    const rows = await db.query('SELECT id, name FROM customers WHERE id = ?', [req.params.id]);
    if (!rows.length) return res.status(404).json({ error: 'No such customer' });
    res.json(rows[0]);
  });
};
