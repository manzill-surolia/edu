"""
The nightly job: test ideas for every source file, as one batch.

The Message Batches API costs half the price; nobody waits for it.
  - The real API: it needs a key.

Run:
  python -m ci.nightly_batch submit
      send the batch, print its id
  python -m ci.nightly_batch collect <id>
      read the results once it has ended
  python -m ci.nightly_batch submit <custom_id> ...
      send again one that failed, or several
"""

from __future__ import annotations

import json
import sys

from claude_env import MODEL, require_key
from review.sources import FIRST_PUSH, SHOP, as_text, labelled, python_files
from runner.claude_cli import load_prompt, load_schema


#   Good practice: Give every batch request a custom_id and put all it needs in its prompt, because results come back in any order and a batch loads no CLAUDE.md.

#   Bad practice: Matching batch results to requests by their position: results come back in any order, so the test ideas for one file land on another.

# We define build_requests(): it makes a batch request for every source file, or only for the custom_ids in only that have to be sent again (-> list[dict]).
def build_requests(only: list[str] | None = None) -> list[dict]:
    # Step 5:

    # shared is the text every request gets, as a batch loads no CLAUDE.md: shop/CLAUDE.md with its name (labelled()), then the shop's tests and fixtures (as_text()).
    shared = labelled(SHOP, "CLAUDE.md") + "\n\n" + as_text(FIRST_PUSH, python_files(FIRST_PUSH, "tests"))

    # files maps each custom_id, such as tests-cart (the file's name without folder and .py), to its file, so a result can be matched back (the braces are a short for loop that builds a dict).
    files = {"tests-" + file.split("/")[-1].removesuffix(".py"): file for file in python_files(FIRST_PUSH)}

    # We start with an empty list of requests.
    requests = []

    # only names the custom_ids to send again after a failure; without it (`only or files`), we go through every custom_id in files.
    for custom_id in only or files:
        # We look up the file that belongs to this custom_id.
        file = files[custom_id]

        # The prompt is prompts/suggest_tests.md (load_prompt()) with the file's name, then the shared text, then the file itself with its name (labelled()).
        prompt = f"{load_prompt('suggest_tests')} {file}\n\n{shared}\n\n{labelled(FIRST_PUSH, file)}"

        # output, sent below as output_config, asks for JSON in the shape of schemas/tests.json, from load_schema("tests"), as --json-schema does for claude -p.
        output = {"format": {"type": "json_schema", "schema": load_schema("tests")}}

        # We append one request: its custom_id beside the params of one Messages API call (the model, max_tokens, output_config and the user message with the prompt).
        requests.append({"custom_id": custom_id,
                         "params": {"model": MODEL, "max_tokens": 16000, "output_config": output,
                                    "messages": [{"role": "user", "content": prompt}]}})

    # We return the list, ready for messages.batches.create().
    return requests


def collect(client, batch_id: str) -> tuple[dict, list[str]]:
    """Finished answers by custom_id, and the ids to send again. Before you do, change what made one fail: a
    higher max_tokens for an answer that was cut off, a shorter file for one that didn't fit."""
    done, again = {}, []
    for item in client.messages.batches.results(batch_id):
        if item.result.type == "succeeded" and item.result.message.stop_reason == "end_turn":
            text = "".join(b.text for b in item.result.message.content if b.type == "text")
            done[item.custom_id] = json.loads(text)["tests"]
        else:  # errored, canceled, expired, or cut off before the answer was complete
            again.append(item.custom_id)
    return done, again


def main() -> None:
    if sys.argv[1:2] not in (["submit"], ["collect"]) or (sys.argv[1] == "collect" and len(sys.argv) < 3):
        sys.exit(__doc__)
    require_key()
    import anthropic

    api = anthropic.Anthropic()
    if sys.argv[1] == "submit":
        only = [arg for arg in sys.argv[2:] if arg != "--live"]
        print(api.messages.batches.create(requests=build_requests(only)).id)
    elif (state := api.messages.batches.retrieve(sys.argv[2]).processing_status) != "ended":
        print(f"Not ready: {state}. Most batches end within an hour; the limit is 24 hours.")
    else:
        finished, resend = collect(api, sys.argv[2])
        for custom_id, tests in finished.items():
            print(custom_id, *(f"  {t['name']}: {t['covers']}" for t in tests), sep="\n")
        print(f"send again: {' '.join(resend) or 'none'}")


if __name__ == "__main__":
    main()
