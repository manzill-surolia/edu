"""
What the code says: where a name is defined, and every place it is used.

It reads Python files with `ast`, the standard library's parser.
  - The parser drops comments and keeps quoted text apart from names,
    so neither can turn up as a use.
  - The files in codebase/ are only read, never run.
"""

from __future__ import annotations

import ast
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1] / "codebase" / "teamcal"
FUNCTIONS = (ast.FunctionDef, ast.AsyncFunctionDef)
COMPREHENSIONS = (ast.ListComp, ast.SetComp, ast.DictComp, ast.GeneratorExp)
INNER = (*FUNCTIONS, ast.ClassDef, ast.Lambda, *COMPREHENSIONS)


def text_files(root: Path) -> dict[str, str]:
    """{"teamcal/sign_in.py": its text} for every file of the codebase."""
    paths = [p for p in sorted(root.rglob("*")) if p.is_file() and "__pycache__" not in p.parts]
    return {p.relative_to(root.parent).as_posix(): p.read_text(encoding="utf-8") for p in paths}


def outer(node: ast.AST):
    """Everything in a module or a class that isn't inside a function: also what stands under an `if` or a `try`."""
    for child in ast.iter_child_nodes(node):
        yield child
        if not isinstance(child, INNER):
            yield from outer(child)


def role(parent: ast.AST, child: ast.AST) -> str:
    """How a name is used, seen from the piece of code around it."""
    if isinstance(parent, ast.Call) and child is parent.func:
        return "call"
    if isinstance(parent, ast.ClassDef) and child in parent.bases:
        return "base class"
    hints = (getattr(parent, "annotation", None), getattr(parent, "returns", None))
    return "type hint" if child in hints else "other use"


class CodeIndex:
    """The definitions and the imports of one codebase. It keeps every name in full: teamcal.user_service.UserService."""

    def __init__(self, root: Path = ROOT):
        self.files = {file: text for file, text in text_files(root).items() if file.endswith(".py")}
        self.trees = {file: ast.parse(text, file) for file, text in self.files.items()}
        self.module = {file: file.removesuffix(".py").removesuffix("/__init__").replace("/", ".") for file in self.files}
        self.defined: dict[str, dict] = {}  # full name -> file, line, kind, text
        self.imported: dict[str, str] = {}  # teamcal.invites.People -> teamcal.user_service.UserService
        for file in self.files:
            self._read_definitions(file)
        for file in self.files:
            self.imported |= {f"{self.module[file]}.{name}": full for _, _, name, full, _ in self._imports(file)}

    def _place(self, file: str, line: int, **more) -> dict:
        return {"file": file, "line": line, **more, "text": "".join(self.files[file].splitlines()[line - 1:line]).strip()}

    def _read_definitions(self, file: str) -> None:
        module = self.module[file]
        self.defined[module] = self._place(file, 1, kind="module")
        for node in outer(self.trees[file]):
            if isinstance(node, ast.Name) and isinstance(node.ctx, ast.Store):
                self.defined.setdefault(f"{module}.{node.id}", self._place(file, node.lineno, kind="constant"))
            elif isinstance(node, (*FUNCTIONS, ast.ClassDef)):
                kind = "class" if isinstance(node, ast.ClassDef) else "function"
                self.defined[f"{module}.{node.name}"] = self._place(file, node.lineno, kind=kind)
                for part in outer(node) if kind == "class" else ():
                    if isinstance(part, FUNCTIONS):
                        self.defined[f"{module}.{node.name}.{part.name}"] = self._place(file, part.lineno, kind="method")

    def _imports(self, file: str):
        """For every imported name: the statement's line, its own line, the name used here, its full name, its module."""
        above = self.module[file].split(".") + ([""] if file.endswith("__init__.py") else [])
        for node in ast.walk(self.trees[file]):
            if isinstance(node, ast.Import):
                for a in node.names:  # `import a.b` gives this file the name a, `import a.b as c` the name c
                    first = a.name if a.asname else a.name.split(".")[0]
                    yield node.lineno, a.lineno, a.asname or first, first, a.name
            elif isinstance(node, ast.ImportFrom):
                source = ".".join([*(above[:-node.level] if node.level else []), *([node.module] if node.module else [])])
                everything = [full.rpartition(".")[2] for full in self.defined if full.rpartition(".")[0] == source]
                for a in node.names:  # `from x import *` stands for everything that x defines
                    for name in everything if a.name == "*" else [a.name]:
                        yield node.lineno, a.lineno, a.asname or name, f"{source}.{name}", source

    def _origin(self, full: str) -> str:
        """Follow a name through the files that import it and pass it on, back to where it was defined."""
        seen = set()
        while full in self.imported and full not in seen:
            seen.add(full)
            full = self.imported[full]
        return full

    def _meaning(self, node: ast.AST, module: str, local: frozenset) -> str | None:
        """The full name an expression stands for: `People` in invites.py -> teamcal.user_service.UserService."""
        if isinstance(node, ast.Name) and node.id not in local:
            full = f"{module}.{node.id}"
            return self._origin(full) if full in self.imported or full in self.defined else None
        if isinstance(node, ast.Attribute) and (owner := self._meaning(node.value, module, local)):
            return self._origin(f"{owner}.{node.attr}")
        return None

    def _uses(self, node: ast.AST, module: str, local: frozenset = frozenset()):
        """(line, how, full name) for every name under this piece of code. A variable of a function or a
        comprehension doesn't count. It hides a name only in there: the code around may still use it."""
        inside = local
        if isinstance(node, (*FUNCTIONS, ast.Lambda)):
            own = {n.arg for n in ast.walk(node.args) if isinstance(n, ast.arg)}
            own |= {n.id for n in outer(node) if isinstance(n, ast.Name) and isinstance(n.ctx, ast.Store)}
            inside = local | own - {name for n in outer(node) if isinstance(n, ast.Global) for name in n.names}
        elif isinstance(node, COMPREHENSIONS):
            local = local | {n.id for part in node.generators for n in ast.walk(part.target) if isinstance(n, ast.Name)}
        for field, value in ast.iter_fields(node):
            now = inside if field == "body" else local  # defaults and type hints belong to the code around the function
            for child in value if isinstance(value, list) else [value]:
                if isinstance(child, ast.AST):
                    if full := self._meaning(child, module, now):
                        yield child.lineno, role(node, child), full
                    yield from self._uses(child, module, now)

    def find(self, name: str) -> dict[str, dict]:
        """Every definition with this name, by its full name. A name nobody defines is an error, not an empty list."""
        found = {full: place for full, place in self.defined.items() if full == name or full.endswith(f".{name}")}
        if not found:
            near = sorted({full.rpartition(".")[2] for full in self.defined if full.lower().endswith(f".{name.lower()}")})
            hint = (f"Did you mean {' or '.join(near)}? Upper and lower case count." if near else
                    "Give the exact name, without brackets. For part of a name, a library or any other text use grep_files.")
            raise LookupError(f"found no class, function, method, constant or module called {name!r}. {hint}")
        return found

    def references(self, symbol: str) -> list[dict]:
        """Every place that uses the one class, function, constant or module with this name."""
        found = self.find(symbol)
        followed = [full for full, place in found.items() if place["kind"] != "method"]
        if not followed:
            owner, _, method = next(iter(found)).rpartition(".")
            raise LookupError(f"{method!r} is a method of {owner}. The code does not say which class an object has, so its "
                              f"calls can't be listed. Search for the text instead: grep_files with \\.{method}\\(")
        if len(followed) > 1:
            raise LookupError(f"{len(followed)} things are called {symbol!r}. Call again with one full name: "
                              f"{', '.join(followed)}")

        # Step 5: Return actual code references: every use by what a name stands for, not how it is spelled.
        #
        #   In invites.py the class is imported "as People", so the letters UserService never stand where it is used there, and a text search misses those two uses while it finds comments instead. A real reference is a piece of code that means the class, whatever it is called at that spot.
        #
        #   Good practice: Make each tool return exactly what its description promises, because Claude trusts the description and builds its answer on the result.
        #   Bad practice: Backing a "find every use" tool with a plain text search: it misses a class imported under another name ("as People"), and Claude reports a wrong list.
        #
        #   So the code is parsed with ast, which reads it the way Python does and leaves comments out, and every name is followed back through its imports to what it means: references(symbol) does it for each file in self.trees, as the new description promises.
        # target is the full name of the one thing self.find(symbol) found; places keeps each use once, by file and line.
        target, places = followed[0], {}
        # home is where it is defined: the definition itself is not a use.
        home = (found[target]["file"], found[target]["line"])
        for file, tree in self.trees.items():
            # self._imports(file) gives every import line, also "import X as Y", and those that bring in target count.
            uses = [(line if self._origin(full) == target else start, "import") for start, line, _, full, source in
                    self._imports(file) if target in (self._origin(full), source)]
            # self._uses(tree, module) walks every name of the code and gives its line, how it is used and what it stands for; those that stand for target count.
            uses += [(line, how) for line, how, full in self._uses(tree, self.module[file]) if full == target]
            for line, how in uses:
                places.setdefault((file, line), self._place(file, line, how=how))
        # The uses go back sorted by file and line, without the definition at home.
        return [places[at] for at in sorted(places) if at != home]
