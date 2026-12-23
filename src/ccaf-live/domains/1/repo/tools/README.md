# tools · What Claude can call at the claims desk

| File | Exam page | What it does |
| --- | --- | --- |
| `claim_tools.py` | D1.1 | The six definitions Claude reads (`TOOLS`) and the code that runs a call (`call_tool`) |
| `risk_tools.py` | D1.2 | The risk desk's tools: three for the coordinator, four for its subagents |
| `note_tools.py` | D1.3 | The approval note's tools: `Agent` for the coordinator, and two more for its subagents |
| `email_tools.py` | D1.4 | The email desk's tools: one check, three look-ups, one plan, a payment or a person |
| `payout_tools.py` | D1.5 | The payout desk's tools: three systems to read, a payout or a person |
| `audit_tools.py` | D1.6 | The audit desk's tools for an open question: a plan, one look-up at a time, the cause |
| `folder_tools.py` | D1.7 | The long claim's tools: read a document, keep the findings, file a settlement |

The claims desk (`claim_tools.py`):

| Tool | When it fits | In the library page's invoice agent |
| --- | --- | --- |
| `read_claim` | First, for every claim | `extract_invoice_data` |
| `check_policy` | From $250; a smaller claim skips it | `validate_against_contract` |
| `check_fund` | The policy pays from the storm fund | `check_budget_hold` |
| `get_approver` | The fund is on hold | `get_approval_exception` |
| `route_for_payment` | Last, for a claim that can be paid | `route_for_approval` |
| `hand_to_person` | Instead of a payment, when the claim can't be paid | the escalation |

When a tool needs a text, a missing, `null` or blank one comes back as an error, never as a crash or as "nothing found"
(`text_in()` in `claim_tools.py` checks most of them). One tool differs: `verify_customer` with a blank policy number answers
`verified_status` false, so the email goes to a person.

The risk desk (`risk_tools.py`):

| Tool | Who has it | What it does |
| --- | --- | --- |
| `judge_claim` | the coordinator | Says if a claim is routine or unusual, before anybody starts |
| `start_subagent` | the coordinator | Runs one subagent on the claim. Its description lists the three and when each one fits |
| `hand_to_person` | the coordinator | Gives the claim to a person when an important part is missing |
| `search_incidents` | `incident-search` | Searches the archive. A timeout is an error; an empty list is an answer |
| `read_policy`, `read_building` | `policy-analysis` | The cover and its clauses; the facts about the building |
| `write_report` | `synthesis` | Files the report. The desk adds the claim and what the report was made from |

The approval note (`note_tools.py`), which also uses `search_incidents`, `read_policy` and `read_building`:

| Tool | Who has it | What it does |
| --- | --- | --- |
| `Agent` (the exam: `Task`) | the coordinator | Starts one subagent with `subagent_type`, `description` and `prompt`. The prompt is all it gets |
| `hand_to_person` | the coordinator | Gives the claim to a person when no note can be written |
| `read_shop` | `shop-check` | The trade register's entries on a repair shop, each with its date |
| `file_note` | `note-writer` | Files the note: per point the text, the source and the date |

The email desk (`email_tools.py`). The gate in `workflow/gate.py` decides whether a call runs:

| Tool | What has to be done before it | In the library page's support agent |
| --- | --- | --- |
| `verify_customer` | nothing | `get_customer_identity`, with the same `verified_status` |
| `read_damage`, `read_payments`, `read_account` | the sender is verified | `lookup_order` and the other look-ups |
| `combine_findings` | every concern was looked into | the step that brings the findings together |
| `pay_claim` | the findings are combined, and the total is inside the desk's limit | `process_refund` |
| `hand_to_person` | the sender check has failed, or the findings are combined | the escalation |

The payout desk (`payout_tools.py`). The hooks in `hooks/` run around these tools:

| Tool | What it returns before a hook has seen it | In the library page's refund agent |
| --- | --- | --- |
| `get_policy` | Seconds since 1970, a status number | `get_customer` |
| `get_claim` | An ISO 8601 time, a status word | `lookup_order` |
| `get_last_payout` | `MM/DD/YYYY`, a status of two letters | `legacy_refund_history` |
| `pay_out` | Pays any amount up to the invoice | `process_refund` |
| `hand_to_person` | Gives the claim to a person | the escalation to a manager |

The audit desk (`audit_tools.py`). `decomposition/open_question.py` keeps the plan and the results. The check of a claim file
needs no tools: each of its calls gets one text and returns one answer.

| Tool | When it runs |
| --- | --- |
| `write_plan` | Before the first look-up, and again when a result changes what is worth doing. The new plan replaces the old one |
| `compare_months` | Only for a look-up that is on the plan. Returns October, November and the dollars that the difference explains |
| `report_cause` | Only when the look-ups explain 80% of the rise. Below that it returns an error with the share so far |

The long claim (`folder_tools.py`). Every session has the same three, a resumed one and a fork too:

| Tool | What it does |
| --- | --- |
| `read_document` | Returns a document as it is now, with its version. `sessions/long_claim.py` notes that version |
| `save_findings` | Keeps short results by subject, each with the documents it rests on. They are what a summary is made from |
| `propose_settlement` | Files one settlement for Dana Cole to choose from, and adds the standstill. Refused while a document the session knows is out of date |

A tool that fails still returns a result, with `isError` set. The loop sends it back marked `is_error`, and Claude can
try something else.

**Remember:** Claude chooses a tool by its description. "Use it after ..., skip it when ..." is what makes the choice good.
