const app = require("./app");
const connection = require("./db/connection");

// Returns stop(): finish the open requests first, then close the database.
async function start(port = 3000) {
  await connection.connect();
  const server = app.listen(port);
  return {
    stop: () => new Promise((done) => server.close(async () => {
      await connection.close();
      done();
    })),
  };
}

if (require.main === module) {
  start().then(({ stop }) => process.once("SIGTERM", stop));
}

module.exports = { start };
