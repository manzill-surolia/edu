# The PostgreSQL database of one environment. infra/main.tf uses this module.
variable "environment" {
  type        = string
  description = "Goes into the name, so that nobody mixes up staging and production."
}

variable "size" {
  type        = string
  description = "The machine that the database runs on."
}

resource "aws_db_instance" "shop" {
  identifier                  = "quillgate-${var.environment}"
  engine                      = "postgres"
  instance_class              = var.size
  allocated_storage           = 20
  storage_encrypted           = true
  username                    = "shop"
  manage_master_user_password = true # AWS makes the password and keeps it. It is in no file here.

  lifecycle {
    prevent_destroy = true # the orders are in here: a plan that would delete it stops with an error
  }
}
