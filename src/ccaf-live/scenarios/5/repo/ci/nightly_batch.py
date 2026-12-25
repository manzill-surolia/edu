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

# build_requests(): makes one batch request for each source file of the shop, or only for the custom_ids that have to be sent again.
#   def build_requests(...)  makes a function with this name; main()
#                            below and ci/pipeline.py run it
#   only: list[str] | None   input: the custom_ids to send again,
#                            ["tests-cart"], or None for every file
#   = None                   when it is left out: every file
#   -> list[dict]            returns a list of requests, each
#                            {"custom_id": "tests-cart", "params": ...},
#                            ready for messages.batches.create()
def build_requests(only: list[str] | None = None) -> list[dict]:
    # Step 5:

    # A batch loads no CLAUDE.md, so every request carries it: labelled() gives shop/CLAUDE.md with its name on top.
    claude_md = labelled(SHOP, "CLAUDE.md")

    # python_files() names the shop's tests and fixtures in the pull request: tests/conftest.py and tests/test_cart.py.
    test_files = python_files(FIRST_PUSH, "tests")

    # as_text() puts those test files together as one text, each with its name on top.
    tests_text = as_text(FIRST_PUSH, test_files)

    # shared is the text every request gets: CLAUDE.md, an empty line, then the tests.
    shared = claude_md + "\n\n" + tests_text

    # files will map each custom_id to its file, so a result that comes back in any order can be matched to its file.
    files = {}

    # We go through the shop's source files, such as shop/cart.py, one at a time.
    for file in python_files(FIRST_PUSH):
        # We keep the part of the path after the last "/": "cart.py".
        #   file.split("/")  the path in pieces: ["shop", "cart.py"]
        #   [-1]             the last piece: "cart.py"
        file_name = file.split("/")[-1]

        # The custom_id is "tests-" and the file's name without .py: "tests-cart".
        custom_id = "tests-" + file_name.removesuffix(".py")

        # We note which file this custom_id belongs to.
        files[custom_id] = file

    # We start with an empty list of requests.
    requests = []

    # only names the custom_ids to send again after a failure, so if there are any, we send just those.
    if only:
        custom_ids = only
    else:
        # If not, we take files, so every custom_id in it gets a request (going through a dict goes through its keys).
        custom_ids = files

    # We go through the custom_ids one at a time.
    for custom_id in custom_ids:
        # We look up the file that belongs to this custom_id.
        file = files[custom_id]

        # load_prompt() reads prompts/suggest_tests.md, the instructions, without the note at its top.
        instructions = load_prompt("suggest_tests")

        # labelled() gives the file itself, with its name on top.
        file_text = labelled(FIRST_PUSH, file)

        # The prompt is the instructions with the file's name, then the shared text, then the file itself; all the model needs is in it.
        prompt = f"{instructions} {file}\n\n{shared}\n\n{file_text}"

        # load_schema() reads schemas/tests.json, the shape the answer must have.
        schema = load_schema("tests")

        # output, sent below as output_config, asks for JSON in that shape, as --json-schema does for claude -p.
        output = {"format": {"type": "json_schema", "schema": schema}}

        # We append one request: its custom_id beside the params of one Messages API call.
        #   "custom_id": custom_id   says which file it is for: "tests-cart"
        #   "model": MODEL           the model that answers
        #   "max_tokens": 16000      the most tokens the answer may have
        #   "output_config": output  the shape of the answer
        #   "messages": [...]        one user message: the prompt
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
