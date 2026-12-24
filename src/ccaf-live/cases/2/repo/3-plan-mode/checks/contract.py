"""
What the shop promises: each route, who may call it, who answers errors.

  read_routes(shop)             the 12 routes, on Express or on Fastify
  broken_promises(old, new)     what is no longer the same
  check_phase(old, new, phase)  all the code can check after one phase

It reads the files and runs none of them.
  - Something it can't find is a finding to look at, never a pass.
  - What only a running shop shows (CORS, logs) is for `npm test`.
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass

APP, PACKAGES = "src/app.js", "package.json"
QUOTED, ADDRESS = r"""["'`]([^"'`]+)["'`]""", r"""["'`](/[^"'`]*)["'`]"""
SHORT = re.compile(rf"\.(get|post|put|patch|delete)\(\s*{ADDRESS}")  # server.get("/orders", ...
LONG = re.compile(rf"method:\s*{QUOTED}\s*,\s*url:\s*{ADDRESS}")  # server.route({ method: "GET", url: "/orders", ...
HANDLER = re.compile(r"\basync\b|\bfunction\b|\(\s*(?:req|request|_)\b")  # where a route's own code starts
ANSWERS_ITSELF = re.compile(r"success:\s*false|\.(?:code|status)\(\s*[45]\d\d|setErrorHandler")  # an error answer of its own
ANSWERED_BY = {"shared": "the shared handler", "own": "the route itself", "default": "the framework"}  # Route.errors in words


@dataclass(frozen=True)
class Route:
    name: str  # GET /orders
    file: str
    framework: str  # express, fastify, or "nothing" when app.js doesn't use the file
    who: str  # anyone, signed-in customers, staff
    errors: str  # shared: middleware/error-handler.js answers. own: the route does. default: the framework does


def code_of(text: str) -> str:
    """The code without its comments: a guard that is commented out guards nothing."""
    return re.sub(r"(?m)(^|\s)//.*$", r"\1", re.sub(r"(?s)/\*.*?\*/", "", text))


def is_route_file(name: str) -> bool:
    return name.startswith("src/api/") and name.endswith(".js") and not name.endswith(".test.js")


def names_for(app: str, file: str) -> str:
    """A pattern for a file inside app.js: its require() itself, or the names that app.js gives to it."""
    path = re.escape(file.removeprefix("src/").removesuffix(".js"))
    direct = rf"""require\(["'`]\./{path}(?:\.js)?["'`]\)"""
    named = re.search(rf"(?:const|let|var)\s+(\{{[^}}]*\}}|\w+)\s*=\s*{direct}", app)
    return "|".join([direct, *(rf"{word}\b" for word in re.findall(r"\w+", named[1] if named else ""))])


def used_by_app(app: str, file: str) -> str:
    """How app.js brings a route file in: register() is Fastify, use() is Express."""
    call = re.search(rf"""\.(register|use)\(\s*(?:["'`][^"'`]*["'`]\s*,\s*)?(?:{names_for(app, file)})""", app)
    return {"register": "fastify", "use": "express"}[call[1]] if call else "nothing"


def read_routes(shop: dict[str, str]) -> dict[str, Route]:
    """{"GET /orders": Route}, for every route file in src/api/."""
    app, routes = code_of(shop.get(APP, "")), {}
    handler = names_for(app, "src/middleware/error-handler.js")
    shared = {"express": re.search(rf"\.use\(\s*(?:{handler})", app), "fastify": re.search(rf"\.setErrorHandler\(\s*(?:{handler})", app)}
    for file in sorted(filter(is_route_file, shop)):
        code, framework = code_of(shop[file]), used_by_app(app, file)
        everywhere = "".join(re.findall(r"addHook\([^;]*;", code))  # a guard for all routes of the file
        starts = sorted([*SHORT.finditer(code), *LONG.finditer(code)], key=lambda m: m.start())
        # Step 6: Before the implementation guide's first phase, write down from the code what each route must keep.
        #
        #   Say phase 1 moves POST /login and GET /users/:id to Fastify; afterwards they must still be for the same callers and answer errors through the shared handler, or callers notice.
        #
        #   Good practice: before Claude changes code, write down from the current code what each part must keep doing, so every phase can be checked against it.
        #   Bad practice: taking the promises from Claude's own plan: the plan can miss what the code does today, so a phase that breaks a caller still looks done.
        #
        #   A phase can only be checked against promises made before it, so they are read from the code, not from the plan: read_routes(shop) returns a Route for each.
        # Each route's block runs from where it starts to where the next one starts.
        for start, end in zip(starts, [m.start() for m in starts[1:]] + [len(code)]):
            block = code[start.end():end]
            own_code = HANDLER.search(block)
            guards = everywhere + block[:own_code.start() if own_code else len(block)]
            # The guards before the route's own code say who may call it: authenticate for signed-in customers, requireAdmin as well for staff.
            who = "anyone" if "authenticate" not in guards else "staff" if "requireAdmin" in guards else "signed-in customers"
            itself = ANSWERS_ITSELF.search(block) or ANSWERS_ITSELF.search(code[:starts[0].start()])  # or a helper above
            # A route that writes an error answer itself has its own; otherwise the shared handler answers if app.js hands errors to it, else the framework does.
            errors = "own" if itself else "shared" if shared.get(framework) else "default"
            name = f"{start[1].upper()} {start[2]}"
            routes[name] = Route(name, file, framework, who, errors)
    return routes


def broken_promises(old: dict[str, Route], new: dict[str, Route]) -> list[str]:
    """Every difference that somebody who calls the shop would notice."""
    found = [f"{name}: gone, or written so that this check can't find it" for name in old if name not in new]
    found += [f"{name}: a route that wasn't there" for name in new if name not in old]
    for name in (n for n in old if n in new):
        if new[name].framework == "nothing":
            found.append(f"{name}: app.js no longer uses {new[name].file}")
        if old[name].who != new[name].who:
            found.append(f"{name}: was for {old[name].who}, now for {new[name].who}")
        if old[name].errors != new[name].errors:
            found.append(f"{name}: error answers came from {ANSWERED_BY[old[name].errors]}, now from {ANSWERED_BY[new[name].errors]}")
    return found


def packages_missing(shop: dict[str, str]) -> list[str]:
    """Packages that the code asks for and package.json doesn't have."""
    try:
        listed = json.loads(shop.get(PACKAGES, ""))
    except ValueError:
        listed = None
    if not isinstance(listed, dict):
        return ["package.json is not a JSON object"]
    known = {name for part in ("dependencies", "devDependencies") for name in listed.get(part) or {}}
    asked = {name for file, text in shop.items() if file.endswith(".js") for name in re.findall(rf"require\({QUOTED}\)", code_of(text))}
    return [f"package.json doesn't list {name}" for name in sorted(asked - known) if not name.startswith((".", "node:"))]


def check_phase(old: dict[str, str], new: dict[str, str], phase: dict, moves: bool = True) -> list[str]:
    """What is wrong after one phase. An empty list is the only way on to the next phase. With a wrapper, `moves` is
    False: the routes stay on Express."""
    # Step 8: Validate at each step: accept a phase only when the check passes, then continue to Phase 2.
    #
    #   Claude may say phase 1 is done, but done is what the code shows: only the phase's own files changed, its routes run on Fastify, and all 12 routes keep their promises, the waiting ones too.
    #
    #   Good practice: accept each phase only when a check of the code passes, then move to the next; Claude saying 'done' is not a result.
    #   Bad practice: moving on as soon as Claude reports a phase finished: a stray file change or a broken route turns up phases later, mixed in with new edits.
    #
    #   So the next phase starts only on an empty list of findings: check_phase(old, new, phase, moves) compares the shop before and after.
    # A file that changed but is not in the phase is a finding of its own.
    changed = sorted(name for name in old.keys() | new.keys() if old.get(name) != new.get(name))
    found = [f"{name}: changed, but it isn't in this phase" for name in changed if name not in phase["files"]]
    # With a replacement, every route of the phase's files must be on Fastify now.
    routes = read_routes(new)
    found += [f"{r.name}: still on Express" for r in routes.values() if moves and r.file in phase["files"] and r.framework == "express"]
    # broken_promises(read_routes(old), routes) compares each route with its promise from before; packages_missing(new) finds a package the code needs that package.json lacks.
    return found + broken_promises(read_routes(old), routes) + packages_missing(new)
