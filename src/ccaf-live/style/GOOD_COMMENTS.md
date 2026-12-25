# Good code comments: the example to copy

The owner picked this on 2026-12-25 ("Good example of code", "This is expanded and understood"). Write the comments of
all code in this repo this way. It is `reads_the_words()` in `domains/1/repo/loop/old_loops.py`; `good-comments.png` is
the owner's screenshot of it, the middle pane of its task page.

## What makes it good

- **Above the `def`:** one line saying what the function does, then a row for each piece: the `def`, each input with a
  real value (`"CL-301"`), and what it returns.
- **Above each line of code:** one plain sentence saying what that line does, with an empty line before it.
- **Under that sentence, rows only when the line is hard:** each piece of the syntax on the left (`.lower()`), what it is
  here on the right, in a straight column.
- **A simple line gets its sentence and no rows** (`response = ask(client, messages)`).
- **A mistake is named where it happens:** "The mistake: …", and what the right code does instead.

## The code

```python
# reads_the_words(): an old loop that waits for the word "completed" and never looks at stop_reason. The model says "sent to payment", so the loop sends the finished claim back in.
#   def reads_the_words(...)  makes a function with this name; main() in
#                             loop/agent_loop.py and the tests run it
#   client                    the connection to the model
#   claim_id: str             input: the claim's number, "CL-301"
#   -> str                    returns a line that says what it did
def reads_the_words(client, claim_id: str) -> str:
    # The history starts with one message: the request, from the user.
    #   [{...}]                a list with one dict in it
    #   request_for(claim_id)  "New claim CL-301. Decide where it goes."
    messages = [{"role": "user", "content": request_for(claim_id)}]

    # We go round at most 8 times: range(1, 9) counts from 1 to 8.
    for round_no in range(1, 9):
        # ask() sends the whole history to the model and gives back its reply.
        response = ask(client, messages)

        # We append the reply unchanged, as an assistant message.
        messages.append({"role": "assistant", "content": response.content})

        # The mistake: to end, the loop looks for the word "completed" in the reply's text. Today's run_agent() in loop/agent_loop.py ends on stop_reason "end_turn" instead.
        #   words(response)     the text of the reply
        #   .lower()            the same text in small letters
        #   "completed" in ...  True when the word is somewhere in it
        #   break               leaves the for loop
        if "completed" in words(response).lower():  # WRONG: the text decides, and nobody looks at stop_reason
            break

        # We run the tools that the reply asks for; a reply that asks for none gives an empty list.
        results = run_tools(response, call_tool)

        # We append a user message: the results, or a push to go on. The push is what sends a finished claim back in.
        #   results or f"..."  results when it has any, else the text
        #   {claim_id}         filled with the claim's number: "CL-301"
        messages.append({"role": "user", "content": results or f"Not completed yet. Go on with {claim_id}."})

    # We return a line with the number of the last round: "8 rounds, and the word never came".
    return f"{round_no} rounds, and the word never came"
```

The full rules (lengths, words to avoid, named types) are in `../AUTHORING.md`, "Code and output".
