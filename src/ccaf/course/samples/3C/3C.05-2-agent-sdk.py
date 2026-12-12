"""3C.05 · Creating and Configuring Custom Subagents — 2 of 2 (Claude Agent SDK)

The same code-reviewer, defined in code with AgentDefinition instead of a
.claude/agents/ file. The main agent is the orchestrator: it decides to
delegate, writes the task for the subagent, waits for its report and then
answers the user. The subagent's tool calls come back in the stream with
parent_tool_use_id set, so you can tell its work from the orchestrator's.

The demo makes a throwaway git repo with an uncommitted bug, then asks the
main agent to have the change reviewed. dontAsk mode plus the allow list
means nothing runs that isn't listed.

Run: pip install claude-agent-sdk, then log in to Claude Code
     (or set ANTHROPIC_API_KEY). The SDK uses your Claude Code install.
"""

# Standard library: asyncio runs the async SDK; subprocess, tempfile and Path
# build the throwaway git repo.
import asyncio
import subprocess
import tempfile  # a folder that deletes itself afterwards
from pathlib import Path

# The Claude Agent SDK: a subagent definition, the options and query() that
# run the main agent, and the message and block types read from the stream.
from claude_agent_sdk import (
    AgentDefinition,  # a subagent defined in code
    AssistantMessage,  # one turn of output, from main or the subagent
    ClaudeAgentOptions,  # cwd, subagents, tools, permissions, limits
    ResultMessage,  # the final message: outcome and cost
    TextBlock,  # text inside a turn
    ToolUseBlock,  # a tool call inside a turn
    query,  # runs one prompt and streams the messages back
)

# Step 5: the reviewer from 3C.05-1, as code. The fields match the frontmatter.
REVIEWER = AgentDefinition(
    description="Reviews uncommitted changes for bugs, security problems and "  # when to delegate
                "missing tests. Use proactively after code changes.",
    prompt=(  # the subagent's system prompt: its job and its report format
        "You are a senior reviewer. Run `git diff`, read each changed file, "
        "and report problems. Never edit files. Reply only with:\n"
        "VERDICT: approve | changes-needed\n"  # the fixed report the caller reads
        "FINDINGS:\n- [high|medium|low] file:LINE — problem. Fix: change.\n"
        "TESTS: what is untested, or covered"
    ),
    tools=["Read", "Grep", "Glob", "Bash"],  # no Edit or Write
    model="sonnet",  # a subagent can run on a different model from the main agent
    maxTurns=10,  # a cap on the subagent's own turns
)


# Step 6: a throwaway repo with billing.py committed, then an uncommitted
# change that breaks it: percent is no longer divided by 100.
def make_repo(root: Path) -> None:
    # Runs git in the repo with a throwaway identity, so commit works anywhere.
    def git(*args: str) -> None:
        subprocess.run(["git", "-c", "user.name=demo", "-c",
                        "user.email=demo@example.com", *args], cwd=root,  # in the repo
                       check=True, capture_output=True)
    # The correct version, committed as the baseline.
    (root / "billing.py").write_text(
        "def apply_discount(total, percent):\n"
        "    return total * (1 - percent / 100)\n")
    # Commit it, so the next write shows up in git diff.
    git("init", "-q")
    git("add", ".")
    git("commit", "-qm", "billing")
    (root / "billing.py").write_text(  # the uncommitted change under review
        "def apply_discount(total, percent):\n"
        "    return total * (1 - percent)\n")


# The orchestrator: the main agent gets the reviewer as a subagent and a
# prompt that asks it to delegate. Every message is printed as it arrives.
async def main() -> None:
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp).resolve()
        make_repo(root)  # Step 6
        # Step 7: register the reviewer, and allow only what the demo needs.
        options = ClaudeAgentOptions(
            cwd=str(root),  # work inside the throwaway repo
            agents={"code-reviewer": REVIEWER},  # subagents Claude can delegate to
            tools=["Agent", "Read", "Grep", "Glob", "Bash"],  # all Claude can see
            allowed_tools=["Agent", "Read", "Grep", "Glob",  # run without asking;
                           "Bash(git diff *)", "Bash(git status *)"],  # Bash only for git
            permission_mode="dontAsk",  # anything not allowed is denied, not asked
            strict_mcp_config=True,  # no MCP servers: a smaller, cheaper prompt
            max_turns=8,  # limits for the main agent: turns
            max_budget_usd=1.00,  # and spend
        )
        # Step 7: the prompt asks the main agent to delegate the review.
        prompt = ("I changed billing.py. Have the code-reviewer subagent review "
                  "it, then tell me in two lines whether I can commit.")
        last = None  # a background subagent's report arrives as an extra turn
        async for message in query(prompt=prompt, options=options):
            if isinstance(message, AssistantMessage):
                # Step 8: parent_tool_use_id is set on the subagent's messages,
                # so its work can be told apart from the orchestrator's.
                who = "  reviewer" if message.parent_tool_use_id else "main"
                for block in message.content:
                    if isinstance(block, ToolUseBlock):
                        # Show which subagent, command or file each call targets.
                        args = block.input
                        detail = (args.get("subagent_type") or args.get("command")
                                  or args.get("file_path", ""))
                        print(f"{who} → {block.name} {detail}")  # e.g. main → Agent
                    elif isinstance(block, TextBlock) and who == "main":
                        print(f"main: {block.text}")  # only the orchestrator's text
            elif isinstance(message, ResultMessage):
                last = message  # keep the final result for the cost line
        if last:
            print(f"\nDone: {last.subtype}, ${last.total_cost_usd or 0:.4f}")


# Run the demo when the file is run directly.
if __name__ == "__main__":
    asyncio.run(main())
