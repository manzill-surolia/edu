"""
Depot's own MCP server: questions about this codebase that a text search can't answer.

  find_callers      a tool: who calls a function, including through old names and wrappers
  depot://modules   a resource: the list of modules, what each is for and what it imports

The functions are plain Python, so the pages call them directly. serve() puts them behind MCP; page 3's
.mcp.json starts this file as a server, and page 4 is about the tool's description.
"""

from __future__ import annotations

import ast
import os
from pathlib import Path

ROOT = Path(os.environ.get("DEPOT_ROOT") or Path(__file__).resolve().parent / "legacy")

FIND_CALLERS = (
    "Find every place a Python function is called, including calls through import aliases, re-exports and "
    "one-line wrapper functions. Input: the function's own name, e.g. shipping_fee. Returns file, line and "
    "the name used at each call, e.g. {\"file\": \"shop/labels.py\", \"line\": 6, \"called_as\": \"compat.calc\"}. "
    "Use this instead of Grep for 'who calls X' or 'what breaks if I change X': Grep finds only the text X and misses "
    "renamed calls. For plain text, such as an error message or a comment, use Grep."
)


def parse(root: Path) -> dict[str, ast.Module]:
    """{"shop.pricing": syntax tree} for every .py file."""
    found = {}
    for path in sorted(root.rglob("*.py")):
        name = path.relative_to(root).with_suffix("").as_posix().replace("/", ".").removesuffix(".__init__")
        found[name] = ast.parse(path.read_text(encoding="utf-8"))
    return found


def imported_names(tree: ast.Module) -> dict[str, str]:
    """What each imported name stands for: {"price_it": "shop.compat.calc"}."""
    names = {}
    for node in ast.walk(tree):
        if isinstance(node, ast.ImportFrom) and node.module:
            names |= {a.asname or a.name: f"{node.module}.{a.name}" for a in node.names}
        elif isinstance(node, ast.Import):
            names |= {a.asname or a.name: a.name for a in node.names}
    return names


def full_name(node: ast.AST, module: str, names: dict[str, str]) -> str:
    """compat.calc in labels.py -> shop.compat.calc"""
    written = ast.unparse(node)
    first, dot, rest = written.partition(".")
    return names[first] + dot + rest if first in names else f"{module}.{written}"


def find_callers(function: str, root: Path = ROOT) -> list[dict]:
    trees = parse(root)
    same = {f"{m}.{function}" for m, tree in trees.items()
            for n in tree.body if isinstance(n, ast.FunctionDef) and n.name == function}
    if not same:
        raise ValueError(f"no function named {function!r}. Give the bare name, without a module or brackets.")
    # Collect every other name of the function: `calc = pricing.shipping_fee`, and wrappers whose whole
    # body is `return pricing.shipping_fee(...)`. A new name can be renamed again, so repeat until nothing is added.
    before = 0
    while len(same) != before:
        before = len(same)
        for module, tree in trees.items():
            names = imported_names(tree)
            same |= {f"{module}.{alias}" for alias, target in names.items() if target in same}
            for node in tree.body:
                if isinstance(node, ast.Assign) and full_name(node.value, module, names) in same:
                    same |= {f"{module}.{t.id}" for t in node.targets if isinstance(t, ast.Name)}
                if isinstance(node, ast.FunctionDef) and len(node.body) == 1 and isinstance(node.body[0], ast.Return):
                    value = node.body[0].value
                    if isinstance(value, ast.Call) and full_name(value.func, module, names) in same:
                        same.add(f"{module}.{node.name}")
    calls = []
    for module, tree in trees.items():
        names = imported_names(tree)
        for node in ast.walk(tree):
            if isinstance(node, ast.Call) and full_name(node.func, module, names) in same:
                calls.append({"file": module.replace(".", "/") + ".py", "line": node.lineno, "called_as": ast.unparse(node.func)})
    return sorted(calls, key=lambda c: (c["file"], c["line"]))


def modules(root: Path = ROOT) -> list[dict]:
    """The catalogue: every module, its one-line purpose and the project modules it imports."""
    trees = parse(root)
    listing = []
    for module, tree in trees.items():
        targets = imported_names(tree).values()
        uses = sorted(m for m in trees if m != module and any(t == m or t.rpartition(".")[0] == m for t in targets))
        uses = [m for m in uses if not any(other.startswith(m + ".") for other in trees)]  # skip the package itself
        listing.append({"module": module, "about": (ast.get_docstring(tree) or "").split("\n")[0], "uses": uses})
    return listing


def serve() -> None:
    from mcp.server import MCPServer
    from mcp.server.mcpserver.exceptions import ToolError

    # Claude Code shows Claude these instructions at the start, and a tool's description only once Claude looks for it.
    server = MCPServer("code-index", instructions="Who calls what in Depot's Python code. Look for these tools, not Grep, "
                                                  "when asked who calls a function or what breaks if it changes.")

    @server.tool(name="find_callers", description=FIND_CALLERS)
    def find_callers_tool(function: str) -> list[dict]:
        try:
            return find_callers(function)
        except ValueError as exc:  # only a ToolError's words reach Claude; any other error is reported without its text
            raise ToolError(str(exc)) from exc

    @server.resource("depot://modules", name="modules", mime_type="application/json",
                     description="Every Depot module, what it is for and what it imports. Read it before exploring.")
    def modules_resource() -> list[dict]:
        return modules()

    server.run("stdio")


if __name__ == "__main__":
    serve()
