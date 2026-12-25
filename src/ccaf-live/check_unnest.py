"""Checks that un-nested code still does what it did, and is really un-nested (AUTHORING.md, "One line does one thing").

    python check_unnest.py domains/1                         the whole project
    python check_unnest.py domains/1 loop/agent_loop.py      only your files (others may be mid-edit)
    python check_unnest.py domains/1 --base HEAD~1           compare with another commit (origin/main by default)
    python check_unnest.py cases/1/repo/1-tool-ordering      a case study: each is a project of its own

PROBLEM: must be fixed (a function's name, inputs or data changed, a program prints something else, a test fails).
NESTED: a line in a function that holds a step, or that a bullet lights, that still does several things at once."""
import ast
import io
import json
import re
import subprocess
import sys
import tarfile
import tempfile
from pathlib import Path

import build_live as b

LIVE = Path(__file__).resolve().parent
args, ref = sys.argv[1:], "origin/main"
if "--base" in args:
    i = args.index("--base")
    ref = args[i + 1]
    del args[i:i + 2]
where, only = args[0].strip("/"), args[1:]
repo = LIVE / where if "/repo/" in where else LIVE / where / "repo"  # a case study is a project of its own
# The project as it was in the other commit, unpacked in a folder that goes away at the end.
held_by = tempfile.TemporaryDirectory()
base = Path(held_by.name)
top = LIVE.parent.parent
tar = subprocess.run(["git", "archive", f"{ref}:{repo.relative_to(top).as_posix()}"], cwd=top, capture_output=True, check=True).stdout
tarfile.open(fileobj=io.BytesIO(tar)).extractall(base / "repo", filter="data")
bad, nested, changed = [], [], []
ALIAS = r"(dict|list|tuple|set|Callable|[A-Z][A-Za-z]+)\b"
def is_doc(n): return isinstance(n, ast.Expr) and isinstance(n.value, ast.Constant) and isinstance(n.value.value, str)
def alias(n): return isinstance(n, ast.Assign) and len(n.targets) == 1 and isinstance(n.targets[0], ast.Name) and re.fullmatch(r"[A-Z][A-Za-z]+", n.targets[0].id) \
    and isinstance(n.value, (ast.Name, ast.Subscript, ast.BinOp)) and re.match(ALIAS, ast.unparse(n.value))
def expand(ann, names):  # an annotation with the file's type names written out, so a new name is not a change
    if ann is None: return ""
    class X(ast.NodeTransformer):
        def visit_Name(s, n): return X().visit(ast.parse(names[n.id], mode="eval").body) if n.id in names else n
    return ast.unparse(X().visit(ast.parse(ast.unparse(ann), mode="eval").body))
class Bare(ast.NodeTransformer):  # a body without its annotations: a type that got a name there is not a change of the code
    def visit_AnnAssign(s, n): s.generic_visit(n); n.annotation = ast.Constant(0); return n
    def visit_arg(s, n): n.annotation = None; return n
    def visit_FunctionDef(s, n): s.generic_visit(n); n.returns = None; return n
def view(text):
    """(functions: qualified name -> (signature, body dump, node), everything else in order)"""
    tree = ast.parse(text); names = {n.targets[0].id: ast.unparse(n.value) for n in tree.body if alias(n)}; funs, rest = {}, []
    def walk(body, pre):
        for n in body:
            if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef)):
                a = n.args; args = [(x.arg, expand(x.annotation, names)) for x in a.posonlyargs + a.args + a.kwonlyargs + [y for y in (a.vararg, a.kwarg) if y]]
                sig = (args, [ast.dump(d) if d else None for d in a.defaults + a.kw_defaults], expand(n.returns, names), [ast.dump(d) for d in n.decorator_list], type(n).__name__)
                core = n.body[1:] if n.body and is_doc(n.body[0]) else n.body
                funs[pre + n.name] = (sig, "|".join(ast.dump(Bare().visit(ast.parse(ast.unparse(x)))) for x in core), n)
            elif isinstance(n, ast.ClassDef):
                rest.append((pre + n.name, [ast.dump(x) for x in n.bases + n.decorator_list + n.keywords])); walk(n.body, pre + n.name + ".")
            elif is_doc(n) or alias(n): continue
            elif isinstance(n, ast.AnnAssign): rest.append((ast.dump(n.target), expand(n.annotation, names), ast.dump(n.value) if n.value else None))
            else: rest.append(ast.dump(n))
    walk(tree.body, ""); return funs, rest
def depth(n):  # how many calls sit inside each other
    kids = [depth(c) for c in ast.iter_child_nodes(n) if not isinstance(c, (ast.Lambda, ast.stmt))]
    return (1 if isinstance(n, ast.Call) else 0) + max(kids, default=0)
def look(rel, node, lines):
    for n in ast.walk(node):
        at = f"{rel}:{getattr(n, 'lineno', 0)}"
        if isinstance(n, ast.IfExp): nested.append(f"{at}: one-line if/else: {lines[n.lineno - 1].strip()[:90]}")
        if isinstance(n, ast.NamedExpr): nested.append(f"{at}: := inside a line: {lines[n.lineno - 1].strip()[:90]}")
        if isinstance(n, (ast.ListComp, ast.SetComp, ast.DictComp, ast.GeneratorExp)) and (len(n.generators) > 1 or any(g.ifs for g in n.generators)):
            nested.append(f"{at}: a loop in brackets with an if or two fors: {lines[n.lineno - 1].strip()[:90]}")
        if isinstance(n, ast.Assign) and isinstance(n.targets[0], ast.Tuple) and isinstance(n.value, ast.Tuple): nested.append(f"{at}: two results on one line: {lines[n.lineno - 1].strip()[:90]}")
        if isinstance(n, (ast.Assign, ast.AugAssign, ast.AnnAssign, ast.Expr, ast.Return, ast.If, ast.For, ast.While, ast.Raise)):
            top = n.test if isinstance(n, (ast.If, ast.While)) else n.iter if isinstance(n, ast.For) else n.exc if isinstance(n, ast.Raise) else n.value
            if top is not None and depth(top) >= 3: nested.append(f"{at}: a call in a call in a call: {lines[n.lineno - 1].strip()[:90]}")
lit = {}
if where.startswith("domains/"):
    texts = {p.relative_to(repo).as_posix(): p.read_text(errors="ignore") for p in repo.rglob("*.py")}
    for page in json.loads((LIVE / where / "pages.json").read_text())["pages"]:
        for g in (page.get("guide") or {}).values():
            if g.get("file", "").endswith(".py") and "at" in g: lit.setdefault(g["file"], set()).add(g["at"])
STEP = re.compile(r"^\s*# Step \d+:", re.M)
for p in sorted(repo.rglob("*")):
    if not p.is_file() or "__pycache__" in p.parts: continue
    rel = p.relative_to(repo).as_posix(); old = base / "repo" / rel; mine = not only or any(rel == o or rel.startswith(o.rstrip("/") + "/") for o in only)
    if not old.exists(): bad.append(f"{rel}: a new file (nothing may be added)"); continue
    new_t, old_t = p.read_text(errors="ignore"), old.read_text(errors="ignore")
    if p.suffix != ".py":
        if new_t != old_t and mine: bad.append(f"{rel}: changed, but only Python code is split")
        continue
    if new_t != old_t and not mine: continue
    if not mine or rel.startswith("tests/"):
        if new_t != old_t: bad.append(f"{rel}: a test changed (tests stay as they are)")
        continue
    try: (fo, ro), (fn, rn) = view(old_t), view(new_t)
    except SyntaxError as e: bad.append(f"{rel}: doesn't parse: {e}"); continue
    lines = new_t.splitlines()
    held = lambda q, n: q in lit.get(rel, ()) or q.rsplit(".", 1)[0] in lit.get(rel, ()) or STEP.search("\n".join(lines[n.lineno - 1:n.end_lineno]))
    if ro != rn: bad.append(f"{rel}: something outside the functions changed (data, imports, class fields): leave it")
    if list(fo) != list(fn): bad.append(f"{rel}: functions added, removed or moved: {sorted(set(fo) ^ set(fn)) or 'order'}")
    for q in fn:
        if q not in fo: continue
        if fo[q][0] != fn[q][0]: bad.append(f"{rel}: {q}(): its name, inputs, defaults or return type changed")
        here = held(q, fn[q][2])
        if fo[q][1] != fn[q][1]:
            changed.append(f"{rel} {q}()")
            if not here: bad.append(f"{rel}: {q}() changed, but it holds no step and no bullet lights it: put it back")
        if here: look(rel, fn[q][2], lines)
    for mark in (r"^\s*#   (?:Good|Bad) practice:.*$", r"^\s*# Step \d+:.*$"):
        if [x.strip() for x in re.findall(mark, old_t, re.M)] != [x.strip() for x in re.findall(mark, new_t, re.M)]: bad.append(f"{rel}: a Good practice, Bad practice or Step line changed")
    if new_t != old_t:
        olds = set(old_t.splitlines())
        for n, l in enumerate(lines, 1):
            if l in olds or not l.strip().startswith("#"): continue
            if re.search(r"\bClaude\b(?! Code| Agent SDK| API)", l): bad.append(f"{rel}:{n}: say 'the model', not 'Claude'")
            if re.match(r"\s*#   (?!Good practice|Bad practice)", l) and len(l) > 76: bad.append(f"{rel}:{n}: a breakdown row is {len(l)} characters (76 at most; run style/align.py, or shorten)")
            if not re.match(r"\s*#   ", l) and len(l.strip()) > 202: bad.append(f"{rel}:{n}: a comment line of {len(l.strip())} characters (200 at most)")
        if old_t.split('"""')[1:2] != new_t.split('"""')[1:2]: bad.append(f"{rel}: the docstring at the top of the file changed (leave it)")
for o in sorted((base / "repo").rglob("*.py")):
    if 'if __name__ == "__main__"' not in o.read_text(errors="ignore") or "tests" in o.parts: continue
    m = ".".join(o.relative_to(base / "repo").with_suffix("").parts)
    was = b.run_offline(base / "repo", "1", m)[:2]
    for seed in ("1", "2"):
        code, out, err = b.run_offline(repo, seed, m)
        if (code, out) != was: bad.append(f"python -m {m}: prints something else than before (or fails; another agent may be in the middle of an edit): {err.strip()[-300:]}"); break
bad += b.run_tests(repo, where, 1)
if only: print("\n".join("changed " + x for x in changed))
print("\n".join("NESTED " + x for x in nested) or "nothing nested left")
print("\n".join("PROBLEM " + x for x in bad) or "OK: same functions, same output on two runs, tests pass")
sys.exit(bool(bad))
