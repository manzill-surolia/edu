<!--
  Scope: managed policy (organisation). Loaded first, in every session, on every
  machine IT manages. Users cannot turn it off.
  Keep it short and universal. Enforcement lives in managed-settings.json:
    "permissions": { "deny": ["Read(**/.env)", "Bash(curl:*)"] }
-->

# Acme engineering policy

- Never paste customer data, credentials or production logs into a prompt or a file.
  Use the anonymised fixtures in each repository's `fixtures/` folder.
- Third-party code needs a licence check before it is added. Ask in #oss-review.
- Report security findings to the security team, never in a public issue.
- Do not bypass the pre-commit secret scan (`--no-verify` is not allowed).
