# demo · Scripted Claude, so everything runs without a key

| File | Used by |
| --- | --- |
| `impact_replies.py` | `checks/skill_isolation.py` |
| `environments.py` | `checks/server_scopes.py`: what Alice and Carla have set in their shell |
| `plan_replies.py` | `workflow/plan_or_direct.py` |

The replies have the shape of the SDK's response objects. The edits in them are real, but they change a copy of the app in memory. `team_memory` and `rule_loading` need no replies: they only read files.

**Remember:** which files scripted Claude opens or edits is part of the script. It says nothing about how well real Claude does. Use `--live` for that.
