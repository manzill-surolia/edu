"""
The nightly job: test ideas for every source file, through the Message Batches API at half the price.

  python 06_pipeline/nightly_batch.py submit         send the batch, print its id  (real API, needs a key)
  python 06_pipeline/nightly_batch.py collect <id>   read the results once it has ended
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from claude_env import MODEL, require_key  # noqa: E402

PROMPT = ("Suggest pytest tests for the last file. Follow the testing standards, suggest only behaviour that the existing "
          "tests don't check, and expect what the docstrings promise.\n\n")


def labelled(path: Path) -> str:
    return f"=== {path.relative_to(ROOT / 'pr').as_posix()}\n{path.read_text(encoding='utf-8')}"


def build_requests() -> list[dict]:
    # Step 5: One request per file. Results come back in any order, so custom_id is how each one finds its
    # file again. A batch request is one call with no tool loop, and it doesn't load CLAUDE.md, so the standards,
    # the existing tests and the code all go in the prompt.
    schema = json.loads((ROOT / "schemas" / "tests.json").read_text(encoding="utf-8"))
    context = [ROOT / "pr" / "CLAUDE.md", *sorted((ROOT / "pr" / "tests").glob("*.py"))]
    shared = "\n\n".join(labelled(path) for path in context)
    return [{"custom_id": f"tests-{path.stem}",
             "params": {"model": MODEL, "max_tokens": 16000,
                        "messages": [{"role": "user", "content": f"{PROMPT}{shared}\n\n{labelled(path)}"}],
                        "output_config": {"format": {"type": "json_schema", "schema": schema}}}}
            for path in sorted((ROOT / "pr" / "shop").glob("*.py"))]


def collect(client, batch_id: str) -> tuple[dict, list[str]]:
    """Finished answers by custom_id, and the ids to send again."""
    done, again = {}, []
    for item in client.messages.batches.results(batch_id):
        if item.result.type == "succeeded" and item.result.message.stop_reason == "end_turn":
            text = "".join(b.text for b in item.result.message.content if b.type == "text")
            done[item.custom_id] = json.loads(text)["tests"]
        else:  # errored, canceled, expired, or cut off before the answer was complete
            again.append(item.custom_id)
    return done, again


if __name__ == "__main__":
    if sys.argv[1:2] not in (["submit"], ["collect"]) or (sys.argv[1] == "collect" and len(sys.argv) < 3):
        sys.exit(__doc__)
    require_key()
    import anthropic

    api = anthropic.Anthropic()
    if sys.argv[1] == "submit":
        print(api.messages.batches.create(requests=build_requests()).id)
    elif (state := api.messages.batches.retrieve(sys.argv[2]).processing_status) != "ended":
        print(f"Not ready: {state}. Most batches end within an hour; the limit is 24 hours.")
    else:
        finished, resend = collect(api, sys.argv[2])
        for custom_id, tests in finished.items():
            print(custom_id, *(f"  {t['name']}: {t['covers']}" for t in tests), sep="\n")
        print(f"send again: {', '.join(resend) or 'none'}")
