<!--
  Supporting file. It is NOT loaded when the skill triggers; SKILL.md step 2 tells Claude
  to read it. This is progressive disclosure: long formats and examples stay out of the
  context until the moment they are needed.
-->

# Release notes format

```
## <version> · <YYYY-MM-DD>

### Breaking changes
- <what changed>. Migration: <one concrete step>.

### New
- <user-facing feature, one line, starts with a verb>

### Fixed
- <what was wrong, from the user's point of view>
```

## Example

```
## 2.4.0 · 2026-12-01

### Breaking changes
- Refund amounts are now integer cents. Migration: multiply stored decimal amounts by 100.

### New
- Export refunds as CSV from the dashboard.

### Fixed
- Partial refunds no longer show as full refunds in the customer email.
```
