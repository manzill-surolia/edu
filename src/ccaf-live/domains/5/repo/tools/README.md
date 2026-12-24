# tools · What Claude can call

| File | What it does |
| --- | --- |
| `bank_tools.py` | The support desk's five tools: `read_account`, `read_payment`, `open_dispute`, `read_dispute`, `read_field`. `call_tool()` runs one and returns a result or an error with its reason |
| `desk_tools.py` | For `escalation/`: the six tools for a conversation in which it isn't certain yet who is writing: `find_customer`, `read_rules`, `read_records`, `change_phone`, `change_rate`, `hand_to_person`. None of them takes a customer number |
| `market_tools.py` | For `errors/`: one tool for each source about other banks: `search_rates`, `read_document`, `read_register`. `ask_source()` returns what the source has said, unchanged. It looks at the size of a study before it loads it |
| `code_tools.py` | For `exploration/`: `list_files`, `search_code` and `read_file` for a folder of code, which they can't leave or change. Also the definitions of `save_finding` and `explore`, which run in `exploration/` |

The tools of `bank_tools.py` hand over the whole record, as the bank's system returns it. Which fields a conversation needs is decided by the
program: `trim()` in `context/case_facts.py` stands between the two. `read_field` fetches a field that was cut.

**Remember:** a cut result says how much it left out and how to get it. Otherwise Claude takes it for everything there is.
