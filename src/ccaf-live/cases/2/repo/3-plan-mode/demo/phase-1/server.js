const app = require("./app");
const connection = require("./db/connection");

// Returns stop(): finish the open requests first, then close the database.
async function start(port = 3000) {
  await connection.connect();
  app.addHook("onClose", () => connection.close());
  await app.listen({ port, host: "0.0.0.0" }); // without host Fastify answers only this computer, not Docker
  return { stop: () => app.close() };
}

if (require.main === module) {
  start().then(({ stop }) => process.once("SIGTERM", stop));
}

module.exports = { start };
