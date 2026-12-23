const authenticate = require("../middleware/authenticate");
const User = require("../models/user");

module.exports = async (server) => {
  server.get("/users/:id", { preHandler: authenticate }, async (req, reply) => {
    try {
      if (req.user.id !== req.params.id) return reply.code(403).send({ success: false, error: "Forbidden" });
      const { name, email } = await User.findById(req.params.id);
      return reply.send({ success: true, data: { name, email } });
    } catch (err) {
      return reply.code(500).send({ success: false, error: err.message });
    }
  });

  server.patch("/users/:id", { preHandler: authenticate }, async (req, reply) => {
    try {
      if (req.user.id !== req.params.id) return reply.code(403).send({ success: false, error: "Forbidden" });
      const user = await User.findById(req.params.id);
      user.name = req.body.name;
      await user.save();
      return reply.send({ success: true, data: { name: user.name } });
    } catch (err) {
      return reply.code(500).send({ success: false, error: err.message });
    }
  });
};
