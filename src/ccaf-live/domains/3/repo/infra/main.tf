# The machines of the shop on AWS. One set of files for both environments:
#   terraform plan -var-file=staging.tfvars
terraform {
  required_version = ">= 1.9"

  required_providers {
    aws = {
      source  = "hashicorp/aws"
      version = "~> 6.0"
    }
  }
}

provider "aws" {
  region = "eu-central-1"
}

variable "environment" {
  type        = string
  description = "Which shop this is: staging or production."

  validation {
    condition     = contains(["staging", "production"], var.environment)
    error_message = "The environment is staging or production."
  }
}

variable "database_size" {
  type        = string
  description = "The machine that the database runs on, for example db.t4g.small."
}

module "database" {
  source = "./database"

  environment = var.environment
  size        = var.database_size
}
