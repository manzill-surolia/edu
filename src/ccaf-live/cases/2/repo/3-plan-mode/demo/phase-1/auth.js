const jwt = require("jsonwebtoken");
const { badRequest, unauthorized } = require("../lib/app-error");
const passwords = require("../lib/passwords");
const User = require("../models/user");

const tokenFor = (user) => jwt.sign({ id: user.id, role: user.role }, process.env.JWT_SECRET, { expiresIn: "12h" });

module.exports = async (server) => {
  server.post("/sign-up", async (request, reply) => {
    const { name, email, password } = request.body ?? {};
    if (!name || !email || !password) throw badRequest("Name, email and password are needed");
    const user = await User.create({ name, email, password: passwords.hash(password) });
    reply.code(201);
    return { success: true, data: { token: tokenFor(user) } };
  });

  server.post("/login", async (request) => {
    const { email, password } = request.body ?? {};
    const user = await User.findOne({ email: String(email) });
    if (!user || !passwords.matches(String(password), user.password)) throw unauthorized("Wrong email or password");
    return { success: true, data: { token: tokenFor(user) } };
  });
};
