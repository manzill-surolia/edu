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


# We define find_callers(): it finds every call of a function, also through aliases and one-line wrappers, and returns a list of dicts (-> list[dict]): file, line, and the name used there.
def find_callers(function: str, root: Path = ROOT) -> list[dict]:
    # parse(root) reads every .py file under root into a syntax tree: {"shop.pricing": tree}.
    trees = parse(root)

    # same will hold every full name that stands for the function, such as shop.pricing.shipping_fee.
    same = set()

    # We go through each module and its syntax tree (trees.items()).
    for module, tree in trees.items():
        # tree.body holds a module's top-level statements; we look at each one.
        for node in tree.body:
            # A def with this name there (ast.FunctionDef) gives the full name module.function.
            if isinstance(node, ast.FunctionDef) and node.name == function:
                same.add(f"{module}.{function}")

    # If no module defines the function, we raise a ValueError that says to give the bare name (`!r` prints a value the way Python writes it).
    if not same:
        raise ValueError(f"no function named {function!r}. Give the bare name, without a module or brackets.")

    #   Good practice: build a tool for the questions text search answers badly, such as calls under other names, so the model gets exact answers instead of guessing from Grep.

    #   Bad practice: relying on Grep for "who calls shipping_fee?": it misses labels.py's compat.calc and nightly.py's price_it, and the model can't tell they are missing.

    # Step 2:

    # before keeps how many names were known before a round, so we can tell when a round finds nothing new.
    before = 0

    # We repeat while the last round added names: a new name can lead to the next one, as calc leads to price_it.
    while len(same) != before:
        # We note how many names there are at the start of this round.
        before = len(same)

        # We go through each module and its syntax tree again.
        for module, tree in trees.items():
            # imported_names(tree) maps each imported name to what it stands for, e.g. price_it to shop.compat.calc in shop/nightly.py.
            names = imported_names(tree)

            # Every imported name whose target is already in same is one more name for the function (`|=` adds to the set).
            same |= {f"{module}.{alias}" for alias, target in names.items() if target in same}

            # We look at each top-level statement of the module.
            for node in tree.body:
                # An alias such as `calc = pricing.shipping_fee`: if full_name(node.value, module, names) says the right side is the function, each name on the left is added.
                if isinstance(node, ast.Assign) and full_name(node.value, module, names) in same:
                    same |= {f"{module}.{t.id}" for t in node.targets if isinstance(t, ast.Name)}

                # A wrapper is a def whose whole body is one return statement (ast.Return).
                if isinstance(node, ast.FunctionDef) and len(node.body) == 1 and isinstance(node.body[0], ast.Return):
                    # value is what that return gives back.
                    value = node.body[0].value

                    # If it is a call (ast.Call) of the function, such as `return pricing.shipping_fee(...)`, the wrapper's name is another name for it too.
                    if isinstance(value, ast.Call) and full_name(value.func, module, names) in same:
                        same.add(f"{module}.{node.name}")

    # calls will hold one dict per call found.
    calls = []

    # We go through each module and its syntax tree once more, now with all the names known.
    for module, tree in trees.items():
        # imported_names(tree) gives this module's imported names again.
        names = imported_names(tree)

        # ast.walk(tree) visits every node of the tree, also inside functions.
        for node in ast.walk(tree):
            # A call (ast.Call) whose called name full_name() turns into one in same is kept: its file path, line, and the name written there (ast.unparse).
            if isinstance(node, ast.Call) and full_name(node.func, module, names) in same:
                calls.append({"file": module.replace(".", "/") + ".py", "line": node.lineno,
                              "called_as": ast.unparse(node.func)})

    # We return the calls sorted by file, then by line (the lambda gives the sort key).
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
