# reports · Four invented financial reports

| File | What it holds |
| --- | --- |
| `FR-101.txt` to `FR-104.txt` | The reports, as text |
| `labels.json` | The figures a person read in each report, in dollars. null means the report doesn't give it |
| `reader.py` | Reads the reports and the labels |

| Report | The report prints | What the scripted Claude does | What should happen |
| --- | --- | --- | --- |
| `FR-101` | The case study's figures, with the year before in the next column | Takes the net income of the year before | A retry fixes it |
| `FR-102` | Figures in thousands, with a subtotal for product revenue | Takes the subtotal as total revenue | A retry fixes it |
| `FR-103` | Revenue only. Expenses and net income follow later | Answers null, as it should | No retry, a person |
| `FR-104` | A net income that is not revenue minus expenses | Copies it as printed, as it should | One retry, then a person |

In `FR-102` net income is read correctly and revenue isn't. Code that "corrects" net income to revenue minus expenses would
save 1,798,000 there. The report says 2,315,000.

**Remember:** a failed check says that something is wrong. It doesn't say which figure, and it can't say whose mistake it is.
