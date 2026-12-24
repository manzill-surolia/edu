// The shop's staff API. The three conventions of CONVENTIONS.md can be checked against this file and models/.
const fs = require('node:fs');
const path = require('node:path');
const express = require('express');

const app = express();
app.use(express.json());

// The company's sign-in proxy sets this header, and removes it when a caller sends one.
const requireStaff = (req, res, next) => (req.get('x-staff-id') ? next() : res.status(401).json({ error: 'Sign in first' }));
app.use('/api', requireStaff);

const routes = path.join(__dirname, 'routes');
for (const file of fs.readdirSync(routes)) require(path.join(routes, file))(app);

// The error middleware: last, and with four parameters. That is how Express knows it.
app.use((err, req, res, next) => {
  console.error(err);
  res.status(err.status ?? 500).json({ error: err.status ? err.message : 'Internal error' });
});

app.listen(3000);
