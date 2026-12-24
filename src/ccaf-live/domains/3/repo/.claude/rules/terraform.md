---
# The team's standards for Terraform, which describes the shop's machines.
#   - Loaded by: Claude Code, when Claude reads or edits a .tf or .tfvars
#     file below infra/.
#   - The braces stand for both endings, and ** for every folder.
#   - Whoever works on a web page never carries this rule.
#   - Parts: three standards and one example.
# Claude never sees these comment lines.
paths:
  - "infra/**/*.{tf,tfvars}"
---
# Terraform

- What differs between staging and production is a variable, not a fixed value.
- Every variable has a type and a description.
- A resource that holds the shop's data has `prevent_destroy = true`.

```hcl
variable "database_size" {
  type        = string
  description = "The machine that the database runs on, for example db.t4g.small."
}
```
