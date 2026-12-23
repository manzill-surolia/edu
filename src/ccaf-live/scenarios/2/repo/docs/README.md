# docs · Standards that CLAUDE.md imports

| File | Imported by | What it holds |
| --- | --- | --- |
| `coding-standards.md` | `CLAUDE.md` | Exports, dates, logging |
| `log-format.md` | `coding-standards.md` | The shape of a log line |
| `pull-requests.md` | `CLAUDE.md` | What a pull request needs |

```
CLAUDE.md -- @docs/coding-standards.md -- @log-format.md      hop 2: the path starts from docs/
          -- @docs/pull-requests.md                           hop 1
```

This README is not imported, so Claude doesn't get it at launch.

**Remember:** an import loads at launch with the file that names it. It makes `CLAUDE.md` tidier, not cheaper. To load less, use a path rule in `.claude/rules/`.
