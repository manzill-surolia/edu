# templates · The same request, ready for the next module

| File | Exam page | What it does |
| --- | --- | --- |
| `new_module.md` | S4.6 | The task for one new module and its command, with `$blanks` |

`agent/boilerplate.py` cuts off the comment at the top, fills in the blanks and stops when one has no value. In Claude Code, `/new-module` puts in only the file's last two lines, without the comment, and Claude fills in the blanks from the words you type after it. For the next module only the values change:

| Blank | In the demo |
| --- | --- |
| `$module` | `shop/return_labels.py` |
| `$function` | `price_line(weight, zone)` |
| `$purpose` | the price line for a RETURN parcel |
| `$pattern` | `shop/labels.py` |
| `$command` | `return-label` |

**Remember:** the template asks for the same thing every time. It makes sure of nothing: in `agent/boilerplate.py` the hooks check the result.
