const { forbidden, notFound } = require("../lib/app-error");
const authenticate = require("../middleware/authenticate");
const User = require("../models/user");

async function ownProfile(request) {
  if (request.user.id !== request.params.id) throw forbidden("This is not your profile");
  const user = await User.findById(request.params.id);
  if (!user) throw notFound("No such user");
  return user;
}

// A thrown error goes to the shared error handler. No try/catch in a route.
module.exports = async (server) => {
  server.get("/users/:id", { preHandler: authenticate.forFastify }, async (request) => {
    const { name, email } = await ownProfile(request);
    return { success: true, data: { name, email } };
  });

  server.patch("/users/:id", { preHandler: authenticate.forFastify }, async (request) => {
    const user = await ownProfile(request);
    user.name = request.body.name;
    await user.save();
    return { success: true, data: { name: user.name } };
  });
};
