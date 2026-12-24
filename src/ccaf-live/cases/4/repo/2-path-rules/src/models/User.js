const { DataTypes, Model } = require("sequelize");
const sequelize = require("../db/connection");

class User extends Model {}

User.init(
  {
    name: { type: DataTypes.STRING, allowNull: false },
    email: {
      type: DataTypes.STRING,
      allowNull: false,
      unique: true,
      validate: { isEmail: { msg: "Invalid email" } },
    },
  },
  {
    sequelize,
    hooks: {
      beforeValidate(user) {
        user.email = user.email?.trim().toLowerCase();
      },
    },
  },
);

module.exports = User;
