"""
The team's rules for new modules, checked by code.

  - hooks/write_guard.py runs them on every file the agent writes.
  - agent/boilerplate.py runs them once more at the end.
"""

from __future__ import annotations

import ast


def problems_in(source: str) -> list[str]:
    """What is wrong with this module's source code. An empty list means it is up to standard."""
    try:
        tree = ast.parse(source)
    except SyntaxError as exc:
        return [f"syntax error on line {exc.lineno}: {exc.msg}"]
    found = [] if ast.get_docstring(tree) else ["the module has no docstring"]
    for node in ast.walk(tree):
        if isinstance(node, (ast.Import, ast.ImportFrom)):
            names = [getattr(node, "module", None) or "", *(a.name for a in node.names)]
            if any(name.rpartition(".")[2] == "compat" for name in names):
                found.append("it imports shop.compat, which only holds old names: import shop.pricing")
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            args = [a for a in ast.iter_child_nodes(node.args) if isinstance(a, ast.arg)]
            if node.returns is None or any(a.annotation is None for a in args if a.arg not in ("self", "cls")):
                found.append(f"{node.name} has no type hints")
    return found
