"""1C.07 · Session Continuity Across Turns and Failures

Problem: A multi-step task that crashes halfway loses its progress if the state
lives only in memory: the rerun repeats every finished phase and pays for those
calls again. A checkpoint written carelessly can be left half-written by the
crash itself, and one saved by an older version of the code may no longer fit.

Solution: A task in three phases (gather, analyze, write), each one call with one
job, with a durable checkpoint after each: a temp file swapped in with one atomic
rename. Each phase carries forward only the distilled outputs of earlier phases,
and an old checkpoint is migrated, not thrown away. Pass `analyze` as an argument
(or set CRASH_AFTER=analyze) to crash after phase 2, then run it again: the
finished phases are skipped, not repeated.

Flow:
  Start:      load the checkpoint -> migrate an old version
  Each phase: finished? skip it -> run it with distilled outputs -> save atomically ↺
  Crash:      simulated crash after a phase -> rerun resumes from the checkpoint
  Finish:     print the brief -> delete the checkpoint

Run: pip install anthropic, then set ANTHROPIC_API_KEY (or run `ant auth login`).
"""

# Standard library: the checkpoint file, and the optional crash argument.
import json  # the checkpoint is a JSON file
import os  # atomic rename, fsync and file checks
import sys  # reads the crash point from the command line
import tempfile  # a temp folder for the checkpoint

# The Anthropic SDK: the client that sends messages to Claude.
import anthropic

# The model, its client, the checkpoint file, its format version and the task.
MODEL = "claude-opus-5-5"
client = anthropic.Anthropic()  # reads ANTHROPIC_API_KEY from the environment
CHECKPOINT = os.path.join(tempfile.gettempdir(), "ccaf_1c07_checkpoint.json")  # on disk
STATE_VERSION = 2  # the checkpoint format this code writes
TASK = "Should a small bike shop in Lyon start selling cargo e-bikes?"

# PHASE BOUNDARIES: each phase is one call with one job.
PHASES = {  # dicts keep their order, so the phases run top to bottom
    "gather": "List the 5 facts or assumptions that matter most for this decision.",
    "analyze": "Weigh the upside against the risks and make a recommendation.",  # phase 2
    "write": "Write the final brief for the shop owner, about 100 words.",
}


# Step 2: reads checkpoints written by older versions of this code.
def migrate(state: dict) -> dict:
    """STATE VERSIONING: upgrade an old checkpoint instead of throwing it away."""
    if state.get("state_version", 1) == 1:  # no version stamp means v1
        # v1 kept one {"done": {phase: output}} map; v2 keeps order and data apart.
        done = state["done"]
        state = {"state_version": 2, "completed": list(done), "outputs": dict(done)}
    return state


# Step 1: resume from the checkpoint if there is one, or start empty.
def load() -> dict:
    if not os.path.exists(CHECKPOINT):
        return {"state_version": STATE_VERSION, "completed": [], "outputs": {}}  # fresh
    with open(CHECKPOINT, encoding="utf-8") as f:
        return migrate(json.load(f))  # Step 2: upgrade it if it is old


# Step 5: writes the checkpoint so that a crash can never leave it half-written.
def save(state: dict) -> None:
    """DURABLE CHECKPOINT: write a temp file, then swap it in with one atomic rename."""
    tmp = CHECKPOINT + ".tmp"  # write beside the real file, never over it
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(state, f, indent=2)
        f.flush()  # push Python's buffer to the operating system
        os.fsync(f.fileno())  # and the operating system's buffer to the disk
    os.replace(tmp, CHECKPOINT)  # a crash leaves the old file or the new, never half


# Step 4: one call runs one phase, seeing only the distilled outputs of earlier ones.
def run_phase(phase: str, outputs: dict[str, str]) -> str:
    # MEMORY HYGIENE: carry forward short distilled outputs, never raw transcripts.
    carried = "\n".join(f"[{p}] {text}" for p, text in outputs.items()) or "(none)"
    response = client.messages.create(  # a fresh call: no earlier transcript
        model=MODEL,
        max_tokens=16000,
        # The system prompt asks for a short result the next phase can build on.
        system="You run one phase of a research task. Reply with the phase result "
        "only, distilled to what the next phase needs, in under 120 words.",
        messages=[{  # the task, earlier outputs and this phase's job
            "role": "user",
            "content": f"Task: {TASK}\n\nEarlier phases:\n{carried}\n\n"  # distilled only
            f"This phase ({phase}): {PHASES[phase]}",
        }],
    )
    # A cut-off reply is not a finished phase, so don't checkpoint it.
    if response.stop_reason != "end_turn":
        raise RuntimeError(f"{phase} stopped early: {response.stop_reason}")
    return "".join(b.text for b in response.content if b.type == "text").strip()


# Runs the phases in order, skipping finished ones and checkpointing after each.
def main(crash_after: str | None) -> None:
    state = load()  # Steps 1-2: resume from the checkpoint, if there is one
    for phase in PHASES:
        # Step 3: a phase finished by an earlier run is skipped, not repeated.
        if phase in state["completed"]:
            print(f"skipped  {phase} (checkpointed by an earlier run)")
            continue
        state["outputs"][phase] = run_phase(phase, state["outputs"])  # Step 4
        state["completed"].append(phase)
        save(state)  # Step 5: checkpoint at every phase boundary ↺
        print(f"ran      {phase}, checkpoint v{state['state_version']} saved")
        # Step 6: the simulated crash comes after the checkpoint is safely on disk.
        if phase == crash_after:
            raise RuntimeError(f"simulated crash after {phase}; run again to resume")
    print("\n" + state["outputs"]["write"])  # Step 8: the final brief
    os.remove(CHECKPOINT)  # Step 9: task finished, so leave no stale state behind


# The crash point comes from the first argument, or from CRASH_AFTER if there is none.
if __name__ == "__main__":
    # Step 7: after a simulated crash, just run again: load() resumes the task.
    main(sys.argv[1] if len(sys.argv) > 1 else os.environ.get("CRASH_AFTER"))
