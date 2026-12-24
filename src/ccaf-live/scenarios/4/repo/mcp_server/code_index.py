"""
What the code-index server knows: who calls what, and which modules exist.

  find_callers   who calls a function, also under other names and wrappers
                 (the server's tool)
  modules        every module, what it is for and what it imports
                 (the server's resource, depot://modules)

Plain Python on the syntax tree, so other files can call it directly.
mcp_server/server.py offers it over MCP.
"""

from __future__ import annotations

import ast
import os
from pathlib import Path

DEPOT = Path(__file__).resolve().parents[1] / "legacy" / "depot"
ROOT = Path(os.environ.get("DEPOT_ROOT") or DEPOT)  # .mcp.json passes DEPOT_ROOT to the server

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
    for name in sorted(names, key=len, reverse=True):  # longest first: `import shop.pricing` is one name
        if written == name or written.startswith(name + "."):
            return names[name] + written[len(name):]
    return f"{module}.{written}"


def find_callers(function: str, root: Path = ROOT) -> list[dict]:
    """Every call of the function, also through aliases and one-line wrappers: file, line, and the name used there."""
    trees = parse(root)
    same = set()
    for module, tree in trees.items():
        # tree.body holds a module's top-level statements; a def with this name there gives the full name module.function.
        for node in tree.body:
            if isinstance(node, ast.FunctionDef) and node.name == function:
                same.add(f"{module}.{function}")
    if not same:
        raise ValueError(f"no function named {function!r}. Give the bare name, without a module or brackets.")

    # Step 2: Build one of the more capable MCP tools: collect every other name of the function from the syntax tree.
    #
    #   find_callers is one of the team's developer productivity tools, and it must find the calls a Grep for shipping_fee can't: labels.py writes compat.calc and nightly.py writes price_it, and both are shipping_fee.
    #
    #   Good practice: build a tool for the questions text search answers badly, such as calls under other names, so Claude gets exact answers instead of guessing from Grep.
    #   Bad practice: relying on Grep for "who calls shipping_fee?": it misses labels.py's compat.calc and nightly.py's price_it, and Claude can't tell they are missing.
    #
    #   So instead of the text, the code reads Python's syntax tree (the code broken down into imports, names and calls) and gathers every name that stands for the function: find_callers(function, root).
    # The while loop repeats until a pass adds no name, because a new name can be renamed again: nightly's price_it is compat's calc.
    before = 0
    while len(same) != before:
        before = len(same)
        for module, tree in trees.items():
            # imported_names(tree) maps each imported name to what it stands for, so `calc as price_it` adds shop.nightly.price_it.
            names = imported_names(tree)
            same |= {f"{module}.{alias}" for alias, target in names.items() if target in same}
            for node in tree.body:
                # An alias such as `calc = pricing.shipping_fee`: full_name(node.value, module, names) says the right side is the function.
                if isinstance(node, ast.Assign) and full_name(node.value, module, names) in same:
                    same |= {f"{module}.{t.id}" for t in node.targets if isinstance(t, ast.Name)}
                # A wrapper whose whole body is one `return pricing.shipping_fee(...)` call is another name for it too.
                if isinstance(node, ast.FunctionDef) and len(node.body) == 1 and isinstance(node.body[0], ast.Return):
                    value = node.body[0].value
                    if isinstance(value, ast.Call) and full_name(value.func, module, names) in same:
                        same.add(f"{module}.{node.name}")

    calls = []
    for module, tree in trees.items():
        names = imported_names(tree)
        for node in ast.walk(tree):
            if isinstance(node, ast.Call) and full_name(node.func, module, names) in same:
                calls.append({"file": module.replace(".", "/") + ".py", "line": node.lineno,
                              "called_as": ast.unparse(node.func)})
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
