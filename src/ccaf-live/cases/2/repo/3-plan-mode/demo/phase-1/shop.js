// Every test uses this file: the whole shop over HTTP, with made-up data in place of MongoDB.
process.env.NODE_ENV = "test";
process.env.JWT_SECRET = "only-for-tests";

const jwt = require("jsonwebtoken");
const request = require("supertest");
const app = require("../app");
const connection = require("../db/connection");
const passwords = require("../lib/passwords");
const Order = require("../models/order");
const Product = require("../models/product");
const User = require("../models/user");

const people = {
  mia: { id: "u1", name: "Mia", email: "mia@example.com", role: "customer", password: passwords.hash("blue-kettle") },
  omar: { id: "u2", name: "Omar", email: "omar@example.com", role: "admin", password: passwords.hash("green-lamp") },
  gone: { id: "u9", name: "Gone", role: "customer" }, // has a token, but no longer an account
};
const tables = {
  users: [people.mia, people.omar],
  orders: [{ id: "o1", userId: "u1", state: "paid", items: [{ productId: "p1", quantity: 1 }] }],
  products: [{ id: "p1", name: "Kettle", price: 30, stock: 4 }, { id: "p2", name: "Lamp (green)", price: 45, stock: 0 }],
};

// The few Mongoose calls that the routes use, on the lists above.
function inMemory(model, table) {
  const fits = (row, query) => Object.entries(query).every(([key, value]) =>
    (value instanceof RegExp ? value.test(row[key]) : row[key === "_id" ? "id" : key] === value));
  for (const row of table) row.save = async () => row;
  model.find = async (query) => table.filter((row) => fits(row, query));
  model.findOne = async (query) => table.find((row) => fits(row, query)) ?? null;
  model.findById = async (id) => table.find((row) => row.id === id) ?? null;
  model.create = async (fields) => {
    const row = { id: `new${table.length}`, ...fields, save: async () => row };
    table.push(row);
    return row;
  };
}
inMemory(User, tables.users);
inMemory(Order, tables.orders);
inMemory(Product, tables.products);
connection.isReady = () => true;

const tokenFor = (person, expiresIn = "1h") => jwt.sign({ id: person.id, role: person.role }, process.env.JWT_SECRET, { expiresIn });

async function send(method, url, { as, token, body, raw, origin } = {}) {
  await app.ready();
  let call = request(app.server)[method.toLowerCase()](url);
  if (as || token) call = call.set("authorization", `Bearer ${token ?? tokenFor(as)}`);
  if (origin) call = call.set("origin", origin);
  if (raw) call = call.set("content-type", "application/json"); // sent as it is, readable or not
  const answer = await (body ?? raw ? call.send(body ?? raw) : call);
  return { status: answer.status, body: answer.body, headers: answer.headers };
}

const failure = (code, message) => ({ success: false, error: { code, message } });

module.exports = { send, people, tokenFor, failure, connection };
