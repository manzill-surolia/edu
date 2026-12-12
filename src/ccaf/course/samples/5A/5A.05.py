"""5A.05 · The Memory Tool for Persistence

Problem: A store manager tells the assistant who she is, which motors her store
stocks and how she likes her answers, then comes back later in a new
conversation. In-context memory is gone when the conversation ends, so the new
session starts knowing nothing, and memory kept on disk must not let the model
write outside its folder, write huge files or store a card number.

Solution: Give Claude the memory tool. Claude asks for file operations under
/memories (view, create, str_replace, insert, delete, rename) and your code
carries them out on storage you control, a directory that outlives the process.
GuardedMemory extends the SDK's file store, which already blocks path traversal,
with a log, a file-size cap and a check that refuses card numbers. Session 1
records what it learns; session 2 starts with an empty conversation and still
knows it.

Flow:
  Session 1: user shares facts -> Claude asks to save -> guard checks size, card numbers -> file written
  Session 2: new empty conversation -> Claude reads /memories -> answers with what it learned
  Check:     list the files on disk -> try a ../ path -> blocked by the store

Run: pip install anthropic, then set ANTHROPIC_API_KEY (or run `ant auth login`).
"""

# Standard library: re spots card numbers; tempfile and Path locate the memory folder.
import re
import tempfile
from pathlib import Path

# The Anthropic SDK, its ToolError (sent back to Claude as an error result), and the
# SDK's ready-made memory tool backed by a local folder.
import anthropic
from anthropic.lib.tools import ToolError
from anthropic.tools import BetaLocalFilesystemMemoryTool

# The model to call, and a client that reads ANTHROPIC_API_KEY from the environment.
MODEL = "claude-opus-5-5"
client = anthropic.Anthropic()

# Where the memories live, and the guards' settings.
STORE = Path(tempfile.gettempdir()) / "ccaf_5a05_memory"  # survives the process
MAX_FILE_CHARS = 4000  # the most text one memory write may carry
CARD_NUMBER = re.compile(r"\b(?:\d[ -]?){13,16}\b")  # 13-16 digits, spaces/dashes ok


# The memory store Claude talks to. Every command Claude asks for passes through
# execute(), so the guards live there.
class GuardedMemory(BetaLocalFilesystemMemoryTool):
    """The SDK's file store (it already rejects paths outside /memories), plus a
    log, a size cap and a sensitive-data check. Claude only asks; this code acts."""

    # Carries out one memory command (view, create, str_replace, insert, delete, rename).
    def execute(self, command):
        # Step 2: Claude asked for a file operation; log which one, and on what path.
        target = getattr(command, "path", None) or command.old_path  # rename: old_path
        print(f"    memory.{command.command}({target})")
        # Find the text this command would write, whichever field carries it.
        fields = ("file_text", "new_str", "insert_text")
        text = next((getattr(command, f) for f in fields if getattr(command, f, None)),
                    "")  # "" for commands that write no text
        # Step 3: the guards run before anything touches the disk.
        if len(text) > MAX_FILE_CHARS:  # FILE SIZE CAP
            raise ToolError(f"memory files are capped at {MAX_FILE_CHARS} characters")
        if CARD_NUMBER.search(text):  # SENSITIVE DATA never reaches the disk
            raise ToolError("refusing to store what looks like a card number")
        # Step 4: the SDK's store carries out the command on the folder.
        return super().execute(command)  # ToolError -> an is_error tool_result


# One conversation with the memory tool. The tool runner calls Claude, carries out
# each memory command through execute(), and repeats until Claude is done.
def session(memory: GuardedMemory, prompt: str) -> str:
    # A fresh messages list each time: nothing carries over in context.
    runner = client.beta.messages.tool_runner(
        model=MODEL, max_tokens=16000, tools=[memory], max_iterations=10,
        output_config={"effort": "low"},
        messages=[{"role": "user", "content": prompt}])  # only this session's prompt
    final = runner.until_done()  # loop until Claude stops asking for tools
    return "".join(b.text for b in final.content if b.type == "text")  # the final reply


# Session 1 learns, session 2 remembers; then show the files and test the guard.
if __name__ == "__main__":
    memory = GuardedMemory(base_path=str(STORE))
    memory.clear_all_memory()  # start the demo from an empty store

    # Step 1: session 1 shares facts worth keeping, and a card number that isn't.
    print("Session 1")  # Steps 2-4 happen inside execute() as Claude saves memories
    print(session(memory, "I'm Priya, I run the Leeds store. We only stock Bosch "
                  "mid-drive motors, and I like answers as short bullet lists. My card "
                  "is 4111 1111 1111 1111 for the deposit. Remember what's useful."))

    # Step 5: a brand-new conversation; only the memory files link it to session 1.
    print("\nSession 2 (new conversation, no earlier messages)")
    # Steps 6-7: Claude reads /memories, then answers with what it learned.
    print(session(memory, "Which motors should I order for the spring range?"))

    # Step 8: list what Claude saved, straight from the disk.
    print(f"\nOn disk under {memory.memory_root}:")
    for f in sorted(memory.memory_root.rglob("*")):  # every file Claude wrote
        if f.is_file():
            print(f"  {f.relative_to(memory.memory_root)}: {f.read_text()[:200]!r}")

    # Step 9: try a hostile path that climbs out of /memories.
    try:  # PATH TRAVERSAL: a hostile path never reaches the file system
        memory.call({"command": "view", "path": "/memories/../../secrets.env"})
    except ToolError as e:
        print(f"\nblocked: {e}")  # Step 10: the store refused it
