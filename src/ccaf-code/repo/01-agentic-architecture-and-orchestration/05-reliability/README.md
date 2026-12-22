# 05-reliability · Failing safely (topics 1.11 – 1.14)

| File | Topic |
| --- | --- |
| `error_classification.py` | 1.11 Tool vs. reasoning vs. environment errors, and the right recovery for each |
| `retry_and_fallback.py` | 1.12 Backoff with jitter inside a budget, no retry on 4xx, an ordered fallback chain |
| `guardrails.py` | 1.13 Prompt steers, code enforces: one checkpoint every tool call passes through, plus an audit log |
| `human_escalation.py` | 1.14 Code-checked escalation triggers, an approval gate, and a handoff packet; a timeout means "do not act" |

**Order of defence:** prompt (steer), then schema (shape), then code check (enforce), then human gate (high impact), then audit log (prove).
