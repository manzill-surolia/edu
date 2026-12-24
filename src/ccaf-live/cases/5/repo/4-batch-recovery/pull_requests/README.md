# pull_requests · 200 pull requests without tests

| File | What it does |
| --- | --- |
| `backlog.py` | `backlog()`: the 200, each with its number, its title, the path of its file and the code in it |

A parcel company moves its price lists from spreadsheets into Python. Each of 40 countries has five lists: letters,
parcels, express, freight and returns. One list is one file and one pull request, and one function in it is one postal area.

| Pull requests | The file | Its functions |
| --- | --- | --- |
| 185 | a short list | 3 to 10 |
| 12 | freight in a large country | 91 to 99, so the file is too long for the pretend window |
| 3 | a list that is no longer offered | none: the pull request deletes the file |

They are made up, and the code in them is real Python. The tests in `tests/` run it.

**Remember:** a pull request that deletes a file needs no tests. Leave it out before you send the batch.
