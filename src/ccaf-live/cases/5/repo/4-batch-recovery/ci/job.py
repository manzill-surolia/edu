"""
C5.4 · What each job of the workflow runs

  python -m ci.job submit --live                 send the batch of the night, one request for each pull request
  python -m ci.job wait <id> --live              wait until a batch has ended
  python -m ci.job recover <id> --live           send again what failed, each with its fix
  python -m ci.job collect <id> [<id>] --live    save the tests in generated/, and what is open in batch-metadata/

`recover` and `collect` take every batch of the night, the first one first. After `recover <id>` came a retry batch,
so `recover <id> <retry id>` sends only what failed there too.
"""

from __future__ import annotations

import json
import os
import sys
from pathlib import Path

from pull_requests.backlog import Pull
from recovery.batches import counter, counts, first_batch, wait
from recovery.night import Night
from recovery.report import lines, report

ROOT = Path(__file__).resolve().parents[1]
PATIENCE = 330  # minutes. A job on GitHub's machines is stopped after 360
SMALLEST = 200_000  # the smallest window of Claude's current models, if the API doesn't name one


def output(name: str, value: str) -> None:
    """Print a value, and hand it to the next jobs: GitHub reads name=value lines from the file GITHUB_OUTPUT."""
    print(f"{name}={value}")
    if path := os.environ.get("GITHUB_OUTPUT"):
        with open(path, "a", encoding="utf-8") as file:
            file.write(f"{name}={value}\n")


def read_night(client, pulls: list[Pull], ids: list[str], model: str) -> Night:
    """The night as the API knows it. It keeps results for 29 days, so the jobs hand on nothing but the ids."""
    night = Night(pulls, client.models.retrieve(model).max_input_tokens or SMALLEST, counter(client))
    for batch_id in dict.fromkeys(ids):  # the same id twice would count as two tries
        if (state := client.messages.batches.retrieve(batch_id).processing_status) != "ended":
            raise SystemExit(f"{batch_id} is not ready: {state}. Wait first: python -m ci.job wait {batch_id} --live")
        night.read(client.messages.batches.results(batch_id))
    return night


def recover(client, night: Night) -> str:
    """Send the retry batch. Returns its id, or "" when there is nothing that another try could fix."""
    requests = night.next_batch().requests
    return client.messages.batches.create(requests=requests).id if requests else ""


def save_tests(night: Night, numbers: list[int], root: Path = ROOT) -> list[str]:
    """The test files of these pull requests, as far as they are finished. Returns the names."""
    files = {name: code for number in numbers for name, code in night.tests(number).items()}
    (root / "generated").mkdir(exist_ok=True)
    for name, code in files.items():
        (root / "generated" / name).write_text(code, encoding="utf-8")
    return list(files)


def save(night: Night, ids: list[str], root: Path = ROOT) -> dict:
    """The finished tests, and a note about the night. The note names what is open: green jobs alone would hide it."""
    save_tests(night, night.numbers(), root)
    end = {"batches": list(dict.fromkeys(ids)), **report(night)}
    (root / "batch-metadata").mkdir(exist_ok=True)
    (root / "batch-metadata" / "night.json").write_text(json.dumps(end, indent=2) + "\n", encoding="utf-8")
    return end


def main() -> None:
    from claude_env import LIVE, MODEL, get_client
    from pull_requests.backlog import backlog

    command, *ids = [word for word in sys.argv[1:] if word != "--live"] or ["help"]
    if not (command == "submit" and not ids or command == "wait" and len(ids) == 1 or command in ("recover", "collect") and ids):
        sys.exit(__doc__)
    if not LIVE:  # a job that forgets --live must not report pretend tests as real ones
        sys.exit("These commands call real Claude: add --live. To see the recovery without a key: python -m recovery.run")
    client = get_client([])
    if command == "submit":
        output("batch_id", client.messages.batches.create(requests=first_batch(backlog())).id)
    elif command == "wait":
        try:
            print(f"ended: {counts(wait(client, ids[0], PATIENCE))}")
        except TimeoutError as error:
            sys.exit(str(error))  # red, so "Re-run failed jobs" waits for the same batch
    elif command == "recover":
        output("retry_batch_id", recover(client, read_night(client, backlog(), ids, MODEL)))
    else:
        print("\n".join(lines(save(read_night(client, backlog(), ids, MODEL), ids))))


if __name__ == "__main__":
    main()
