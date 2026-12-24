# backend · The bank's pretend systems

| File | What it holds |
| --- | --- |
| `bank.py` | One account, nine card payments with 40 fields each, and the disputes. A payment can be disputed once, and only for 60 days. The day is fixed |
| `customers.py` | Three customers, two of them called Elena Marsh, and one savings account. `HANDOVERS` holds the cases that wait for a person |
| `rules.py` | What the support desk may decide: four short rules, and the rule that allows each action. They have gaps on purpose |
| `case_files.py` | Complaint K-118: five issues with 20 log entries each. One or two of them explain the issue |
| `loan_contract.py` | The contract of loan LN-88: six pages, 30 clauses. The clause numbers run on over the pages |
| `loan_forms.py` | 500 loan forms a day, online, printed or handwritten, and 150 labelled ones. `text` is what the scanner makes of the paper. It misreads some digits and gives no sign of it. `on_paper()` is what the customer has written |
| `market.py` | Three sources about other banks: a rate portal, a library with one study of 245,000 tokens, and a register of which our key may read only one table. Each one reports an error in its own way. `TROUBLE` plans what goes wrong, `CALLS` keeps every call |
| `papers.py` | Seven papers about the market, each with a name, a link and a day. Two disagree about savings, a newspaper only repeats one of them, and one asks again after five years. The seventh is the table of the register that our key may not read |
| `planning.py` | The planning table of another team. It loads the data of a report into one column for each year, and calls two figures in one column a conflict |
| `core2/` | The code of the bank's core system, 21 small files, to be explored. Its own README says what is where |
| `core2_copy.py` | Makes the copy that gets explored, changes two files in it at night, and lets the code itself decide about SO-15 again |

The account, the payments, the complaint and the loan belong to one made-up customer, Elena Marsh (C-2041), and fit together: the
rate of her loan went up because of clause 18 of her contract, and her rent was paid twice because of three places in `core2/`. `bank.reset()` clears the disputes and sets the first day again, and
`customers.reset()` puts the customers back. `market.reset()` ends all planned trouble. `cause_entries()`, `page_of()`, `CAUSE`,
`on_paper()` and `names_with()` are the right answers. Only checks use them, and no request holds them. `on_paper()` also plays the person who takes a form out.

**Remember:** the systems return everything they have. What Claude gets to see is decided in the programs.
