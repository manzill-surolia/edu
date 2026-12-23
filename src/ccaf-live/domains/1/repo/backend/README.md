# backend · The insurer's pretend systems

| File | What it does |
| --- | --- |
| `store.py` | Customers, policies, claims, funds and approvers, the payments sent, the claims handed to a person, the risk reports, approval notes, audits and settlements filed, and the payouts that a person reads once more, all in memory. `reset()` puts the starting data back, `outcome()` says where a claim really went |
| `accounts.py` | What the email desk looks up: who may write about a claim, the invoice line by line with what was paid, the report on new damage, and the bookings on an account. Nothing in it changes |
| `raw_systems.py` | Three systems that the payout desk asks, each with its own dates and status codes. Nothing in it changes |
| `audit_files.py` | What the audit desk works on: the documents of CL-306 and CL-304, and what was paid in October and November. Nothing in it changes |
| `claim_folder.py` | The five documents of CL-313 and the newer versions that replace four of them. `new_day()` puts them in the folder, `reset()` in `store.py` takes them out |
| `risk_files.py` | What a risk report and an approval note are made from: the policies' clauses, the insured buildings, the trade register and an archive of incidents. Nothing in it changes |

| Claim | Customer | What happened | Invoice | Policy |
| --- | --- | --- | --- | --- |
| CL-301 | C-11 Priya Nair | burst pipe | $1,840.00 | P-21 pays up to $5,000 for water damage |
| CL-302 | C-13 Lucia Ortega | stolen bicycle | $620.00 | P-29 is **not on file** |
| CL-303 | C-12 Tom Becker | storm damage to a roof | $6,400.00 | P-22 pays, but from the storm fund, which is **on hold** |
| CL-304 | C-11 Priya Nair | cracked window | $140.00 | P-21; under $250, so the desk pays it without a check |
| CL-305 | C-14 Omar Haddad | storm-bent garage door | $2,150.00 | P-23 pays up to $8,000 for storm damage |
| CL-306 | C-15 Grace Lim | flooded bakery | $38,000.00 | P-24 pays up to $50,000 for flood damage |
| CL-307 | C-16 Nora Weiss | burst washing machine hose | $750.00 | P-25; $500 was paid before, the drying was left out |
| CL-308 | C-12 Tom Becker | broken shop window | $480.00 | P-22; $400 was paid before |
| CL-309 to CL-312 | four customers | they have paid the shop themselves | see below | the payout desk looks at the dates |
| CL-313 | C-17 Ivan Petrov | printing press, soaked in a storm | $20,000.00 asked for | P-26 pays up to $20,000 for storm damage; the documents change, see below |

`pay()` carries out every order it gets, as the old payment system did. A second order for the same claim is a second
payment, so a loop that works a claim twice shows up here.

`PAYMENTS` holds what the agents pay in a run. What was paid on CL-307 and CL-308 before is in `accounts.py`. The invoice of
CL-307 and the quote for its new damage both have a line called `drying`: it is the same work, and it has to be paid once.
`identify()` says yes only when the policy belongs to the claim and the email came from the address on file.

The incident archive answers for the harbour (P-22) and the old town (P-21, no incidents). For Riverside (P-23, P-24) it
never answers: `search_archive()` raises `TimeoutError`. It does hold incidents there, and one of them says that the river
stayed below the flood mark in the month of CL-306. A timeout read as "nothing found" would hide exactly that.

What `raw_systems.py` says about the claims of the payout desk, as each system writes it:

| Claim | Amount | Damage (claims system) | Policy, start (policy system) | Last payout (payout register) |
| --- | --- | --- | --- | --- |
| CL-309 cracked shop door | $1,260.00 | `2026-12-10T08:05:00Z` | P-22 `1738368000`, 1 February 2025 | `04/09/2026`, 9 April: long before |
| CL-310 burst pipe | $980.00 | `2026-12-03T21:15:00Z` | P-23 `1685577600`, 1 June 2023 | `12/04/2026`, **the day after the damage** |
| CL-311 burst boiler | $4,200.00, **over the cap** | `2026-12-15T06:40:00Z` | P-21 `1709251200`, 1 March 2024 | `02/11/2026`, 11 February: long before |
| CL-312 frozen water pipe | $640.00 | `2026-11-28T17:30:00Z` | P-25 `1796083200`, **1 December 2026** | none |

What `audit_files.py` has on the payouts of two months:

| Kind | October | November | Why it changed |
| --- | --- | --- | --- |
| water | 60 claims, $84,000 | 61 claims, $116,810 | **22 claims were paid twice, $30,800**; one more claim, $1,400; higher invoices, $610 |
| storm | 8 claims, $16,000 | 9 claims, $19,800 | One more claim, $2,000; higher invoices, $1,800 |
| glass | 40 claims, $16,000 | 38 claims, $15,390 | Two claims fewer, -$800; higher invoices, $190 |

`compare()` answers one of these parts at a time. The parts of a kind add up to its whole rise, so no dollar is explained
twice. The invoices of CL-306 in the same file add up to the $38,000 of the claim.

The folder of CL-313 (`claim_folder.py`). Nobody who has read an old version is told about the new one:

| Document | Monday | Replaced |
| --- | --- | --- |
| `STATEMENT` | the press was bought in December 2022 | Thursday: in December **2023** |
| `POLICY` | repair in full; a new machine less 10% for each year of use; $100 for each day of standstill | |
| `REPORT` | the motor is wet, the rollers are dry | Wednesday: the rollers **have rusted** |
| `QUOTE` | repair for $4,200, 10 days | Wednesday: **$9,800, 30 days** |
| `OFFER` | the same press, new, for $20,000, 25 days | Wednesday: **5 days** |

The trade register keeps old entries. Hale Roofing, the shop of CL-303, was warned in 2021 and passed its check in 2026:
without the dates the two entries contradict each other.

**Remember:** the backend is the proof of a run. The agent's answer is only its own report.
