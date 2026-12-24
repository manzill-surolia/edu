<!--
D3.5 · Three customer records, and exactly what the billing program gets for each one
What it is for: Ines had described the result three times, and each time Claude read the description in another way. These
pairs of input and output leave nothing to read in another way. In Claude Code, name the file in your request:
  Write billing_record(customer) in src/api/billing/record.py. The results it must give are in @refine/billing-examples.md
refine/next_message.py puts the examples into its request, without this comment. refine/cases.py checks the code with them.
Parts: one heading per example with what it settles, then the input, then the output. No example settles what another one does.
-->
# Customer record -> billing record

## Example 1: the month comes first, a phone number is digits

Input:

```json
{"id": "C-101", "full_name": "Ada Brandt", "since": "04/03/2021", "phone": "(030) 555-0142", "address": {"street": "Lindenweg 4", "city": "Berlin"}}
```

Output:

```json
{"customer_id": "C-101", "name": "Ada Brandt", "since": "2021-04-03", "phone": "0305550142", "street": "Lindenweg 4"}
```

## Example 2: what the shop doesn't know is null, also when the whole address is missing

Input:

```json
{"id": "C-102", "full_name": "Paul Winter", "since": null, "phone": null, "address": null}
```

Output:

```json
{"customer_id": "C-102", "name": "Paul Winter", "since": null, "phone": null, "street": null}
```

## Example 3: an ISO date stays, an address can lack its street, and a phone number without a digit is null

Input:

```json
{"id": "C-103", "full_name": "Mia Sommer", "since": "2019-11-30", "phone": "unknown", "address": {"city": "Hamburg"}}
```

Output:

```json
{"customer_id": "C-103", "name": "Mia Sommer", "since": "2019-11-30", "phone": null, "street": null}
```
