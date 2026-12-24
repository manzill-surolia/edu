<!--
The worked examples for invoices: three layouts where a field goes wrong.
  - What it is for: "the dates come in many formats" doesn't say
    which date, or how to read one. These examples show it.
  - Who reads it: examples/prompt.py takes out these notes and puts
    the rest behind the instruction of every invoice request.
    Nothing else loads it.
  - After a change, run python -m examples.example_desk: it compares
    the answers with what a person read.
  - Parts of an example: layout and shows (what it is about),
    then <invoice>, <why> and <answer>.
  - No example may come from backend/invoices/:
    the comparison would only show that Claude can copy.
-->
Each example shows a choice that is easy to get wrong, and the reason for the answer. Other layouts will come too. Go by
the reasons there.

<examples>
<!-- Step 3: Add few-shot examples showing correct extraction from documents with varied formats.

Invoices come as scans with O for 0, as mails with four dates in one text, and with dots where the day may come first. Without an example Claude guesses there: it leaves the scan's date null, or picks the wrong date, which is how hallucination creeps into extraction. Reducing hallucination in extraction tasks means showing each of these varied document structures once, with the right answer and the reason.

Good practice: add one worked example, with the right answer and its reason, for each hard layout where Claude would otherwise guess; skip layouts it already reads well.
Bad practice: giving only instructions, like "dates as YYYY-MM-DD", for messy documents: Claude leaves a readable date null or picks the wrong one of several dates.

So invoices.md holds one example per hard layout (scan, mail, dots), each with <invoice>, <why> and <answer>, and none for a plain invoice that is read well: with_examples(INVOICE_TASK, prompt.INVOICES) puts them behind the instruction.
-->
<example layout="scan" shows="letters where digits belong">
<!-- read_examples(text) reads layout and shows from this tag: the run lists them, and marks which of today's layouts had an example. -->
<invoice>
Br0wn Bakery Supp1y
Inv0ice no. B-2O7        Dated Feb 9, 2O26
F1our, 8 bags x 39.80                318.4O
T0tal                               $318.4O
</invoice>
<!-- The <why> is what carries over to a scan that looks different: with_examples() stops the run if gaps(text) finds no reason or no answer. -->
<why>The scanner mixed up 0 and O, and 1 and l. Between digits, in a date and in an amount only a digit makes sense, in a name
only a letter. So the date can be read, and null would be wrong.</why>
<answer>{"supplier": "Brown Bakery Supply", "invoice_number": "B-207", "invoice_date": "2026-02-09", "total": 318.40}</answer>
</example>

<example layout="mail" shows="four dates in one text">
<invoice>
From: Ana Ruiz, Kettle & Cup
Sent: Thursday, March 5, 2026
Hello, the 24 mugs arrived at the shop on February 27. Our invoice KC-88 of March 2 is for $96.50, please pay by April 1.
</invoice>
<why>Only one of the four dates is the invoice's own: the day it was written. The others say when the goods came, when the
mail was sent and when the money is due. The supplier is the firm, not the person who writes.</why>
<answer>{"supplier": "Kettle & Cup", "invoice_number": "KC-88", "invoice_date": "2026-03-02", "total": 96.50}</answer>
</example>

<example layout="dots" shows="is it 05.02. or 02.05.?">
<invoice>
Glashaus Weber        Invoice 2026-114
Date 05.02.2026       Delivered 23.01.2026
40 vases x 29,50                  1.180,00
To pay                        USD 1.180,00
</invoice>
<why>There is no month 23, so on this page the day comes first, and 05.02. is February 5. In the same way the comma stands
before the cents, and the dot only groups the thousands.</why>
<answer>{"supplier": "Glashaus Weber", "invoice_number": "2026-114", "invoice_date": "2026-02-05", "total": 1180.00}</answer>
</example>
</examples>
