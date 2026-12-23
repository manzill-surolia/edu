const express = require("express");
const { notFound } = require("./lib/app-error");
const errorHandler = require("./middleware/error-handler");

const app = express();

// For every request, in this order.
app.use(require("./middleware/request-log"));
app.use(require("./middleware/cors"));
app.use(require("./db/ready"));

// The profile routes are on Fastify now. This comes before express.json(): Fastify reads the body itself.
const server = require("fastify")();
server.register(require("./api/users"));
app.all("/users/:id", async (req, res) => {
  await server.ready();
  server.routing(req, res);
});

app.use(express.json());
app.use(require("./api/auth"));
app.use(require("./api/orders"));
app.use(require("./api/cart"));
app.use(require("./api/checkout"));
app.use(require("./api/products"));
app.use(require("./api/search"));
app.use(require("./api/stock"));

// Nothing above answered. The error handler comes last: it gets every next(err).
app.use((req, res, next) => next(notFound("No such address")));
app.use(errorHandler);

module.exports = app;
