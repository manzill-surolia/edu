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

    #   Good practice: write a task's results to disk before you mark it done, so a crash between the two can never leave a finished task with nothing saved.

    #   Bad practice: marking the task done first: if the process dies before its findings are written, the next run skips the task and those findings are gone.

    # finish(): saves a task's findings to a file of their own first, and only then marks the task done.
    #   def finish(...)       makes a method with this name;
    #                         do_open_tasks() in coordinator/pipeline.py
    #                         calls it as manifest.finish(task, kept)
    #   self                  the Manifest of this run's folder
    #   task: dict            input: the task's entry in manifest.json,
    #                         {"id": "T1", ..., "status": "open"}
    #   findings: list[dict]  input: the task's findings that held up
    #   -> None               returns nothing: it writes two files
    def finish(self, task: dict, findings: list[dict]) -> None:
        # Step 2:

        # We save the findings with write() as the task's id plus .json, through a temporary file it then renames, so a crash can't leave half a file.
        #   self.folder / f"..."  the path of the file in this run's folder
        #   {task['id']}.json     the file's name: "T1.json"
        #   findings              what goes in the file, as JSON
        write(self.folder / f"{task['id']}.json", findings)

        # Only now do we mark the task done: its status becomes "done".
        task["status"] = "done"

        # self.save() writes manifest.json the same safe way, with write().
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
