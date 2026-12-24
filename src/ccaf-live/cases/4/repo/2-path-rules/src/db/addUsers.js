const sequelize = require("./connection");
const User = require("../models/User");

/** Adds a list of people, for example from another system: all of them, or nobody when one is not valid. */
module.exports = function addUsers(people) {
  return sequelize.transaction((transaction) => User.bulkCreate(people, { transaction, validate: true, individualHooks: true }));
};
