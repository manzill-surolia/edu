# tests · What this project holds

| File | Exam page | The rules it holds |
| --- | --- | --- |
| `test_commands.py` | C2.2 | A command at home reaches one person, one in the repository reaches all four. An old copy at home hides the team's file. Typed words land in the right place |
| `test_forked_skill.py` | C2.2 | With a fork, one message comes back and no file content. The subagent sees none of your messages. A run without an answer says so, and a wrong summary is found |

The second half of `test_commands.py` tries the ways a command gets lost in small folders of its own: a line in
`.gitignore`, two files with one name, a README in the commands folder, a `---` that is not in the first line. It also tries
what the typed words become: a missing word, words that no placeholder takes, and a `$` that is no placeholder, as in a price.

```bash
python -m unittest
```

**Remember:** the tests ask what each person gets, not what the files say about themselves.
