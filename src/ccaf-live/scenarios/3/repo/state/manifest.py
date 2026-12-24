"""
The manifest: a file that lists every task and its state.

The saved findings sit next to it, one file per task.
  - A restart reads it and goes on where the last run stopped.
"""

from __future__ import annotations

import json
import os
from pathlib import Path


def write(path: Path, data) -> None:
    """Write to a temporary file, then rename it: a crash can't leave half a file behind."""
    temp = path.with_suffix(".tmp")
    temp.write_text(json.dumps(data, indent=1, ensure_ascii=False), encoding="utf-8")
    os.replace(temp, path)


def read(path: Path):
    return json.loads(path.read_text(encoding="utf-8"))


class Manifest:
    """One research run in one folder: manifest.json, and T1.json, T2.json ... with the findings of each task."""

    def __init__(self, folder: Path):
        self.folder, self.path = folder, folder / "manifest.json"
        self.found = self.path.is_file()  # True: an earlier process left work behind
        self.data = read(self.path) if self.found else {"question": "", "follow_ups": 0, "tasks": []}

    @property
    def tasks(self) -> list[dict]:
        return self.data["tasks"]

    def save(self) -> None:
        self.folder.mkdir(exist_ok=True)
        write(self.path, self.data)

    def add(self, tasks: list[dict]) -> None:
        for task in tasks:
            self.tasks.append({"id": f"T{len(self.tasks) + 1}", **task, "status": "open"})
        self.save()

    def finish(self, task: dict, findings: list[dict]) -> None:
        # Step 2: Save the findings first, then mark the task done: each agent exports state to a known location.
        #
        #   If the process died after T1 was marked done but before its findings were written, run 2 would skip T1 as done, and its two findings about trees would never be written.
        #
        #   Good practice: write a task's results to disk before you mark it done, so a crash between the two can never leave a finished task with nothing saved.
        #   Bad practice: marking the task done first: if the process dies before its findings are written, the next run skips the task and those findings are gone.
        #
        #   So a task's findings go to its own file in the run's folder, T1.json, before manifest.json says done: finish(task, findings) writes them in that order.
        # write(path, data) writes the findings to a temporary file and then renames it, so a crash leaves no half file.
        write(self.folder / f"{task['id']}.json", findings)
        # Only now is the task done, and self.save() writes manifest.json the same way.
        task["status"] = "done"
        self.save()

    def fail(self, task: dict, why: str) -> None:
        task["status"] = f"failed ({why})"
        self.save()

    def open_tasks(self) -> list[dict]:
        return [t for t in self.tasks if t["status"] == "open"]

    def failed_tasks(self) -> list[dict]:
        return [t for t in self.tasks if t["status"].startswith("failed")]

    def not_reached(self) -> list[str]:
        """Searches that never got an answer, in tasks that found something else."""
        return [query for t in self.tasks if t["status"] == "done" for query in t.get("not_reached", [])]

    def findings(self) -> list[dict]:
        """Every saved finding. The tasks keep their order, so the ids are the same after a restart."""
        return [f for t in self.tasks if t["status"] == "done" for f in read(self.folder / f"{t['id']}.json")]
