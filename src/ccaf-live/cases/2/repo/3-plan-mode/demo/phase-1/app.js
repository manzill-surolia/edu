const express = require("express");
const fastify = require("fastify");
const { notFound } = require("./lib/app-error");
const errorHandler = require("./middleware/error-handler");

// Express keeps what runs for every request until phase 3, and the routes that move in phase 2.
const old = express();
old.use(require("./middleware/request-log"));
old.use(require("./middleware/cors"));
old.use(require("./db/ready"));
old.use(["/cart", "/checkout", "/products"], express.json()); // not for all: Fastify reads its own bodies
old.use(require("./api/orders"));
old.use(require("./api/cart"));
old.use(require("./api/checkout"));
old.use(require("./api/products"));
old.use(require("./api/search"));
old.use(require("./api/stock"));
old.use(errorHandler.forExpress);

// One server. A request passes through the Express app first. What it doesn't answer, Fastify does.
const app = fastify();
app.decorateRequest("user", null);
app.setErrorHandler(errorHandler.forFastify);
app.setNotFoundHandler(() => { throw notFound("No such address"); });
app.register(require("@fastify/express")).after(() => app.use(old));
app.register(require("./api/auth"));
app.register(require("./api/users"));

module.exports = app;
