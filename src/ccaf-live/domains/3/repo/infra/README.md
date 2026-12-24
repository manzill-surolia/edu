# infra · The shop's machines

Terraform files that describe what the shop runs on. The programs of this project only look at the names of these files. None of them
starts Terraform.

| File | What it does |
| --- | --- |
| `main.tf` | The provider, the variables of the shop, and the module for the database |
| `database/main.tf` | The PostgreSQL database. It can't be deleted by a plan, because the orders are in it |
| `staging.tfvars`, `production.tfvars` | What differs between the two environments: the name and the size |

To check the files with [Terraform](https://developer.hashicorp.com/terraform/install), without an account and without starting anything:

```bash
terraform -chdir=infra init -backend=false
terraform -chdir=infra validate
```

The standards for these files are in `.claude/rules/terraform.md`. Its pattern is `infra/**/*.{tf,tfvars}`: every folder below `infra/`, and
both kinds of file.

**Remember:** `infra/*.tf` would miss `database/main.tf`, the file with the most to lose.
