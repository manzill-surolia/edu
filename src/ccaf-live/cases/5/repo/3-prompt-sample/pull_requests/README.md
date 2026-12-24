# pull_requests · 200 pull requests without tests

| File | What it does |
| --- | --- |
| `backlog.py` | `backlog()`: the 200, each with its number, its title, the file before and after, and the diff |

Each of 40 clients has its own copy of `billing/`. Five fixes went into every copy, one after the other:

| Numbers | Area | The fix | What differs from client to client |
| --- | --- | --- | --- |
| 1001 to 1040 | login | lock the account | after 3, 4 or 5 wrong tries |
| 1041 to 1080 | refunds | round the amount | 2 decimals or none |
| 1081 to 1120 | payments | refuse a second payment | |
| 1121 to 1160 | reports | the day of the office | the time zone of the office |
| 1161 to 1200 | journal | a negative amount is no sale | the word for it |

They are made up. The files in `billing/` are real, and `backlog.py` puts the changed lines into them.

**Remember:** look at the order before you take a sample. The last five here are all of one kind.
