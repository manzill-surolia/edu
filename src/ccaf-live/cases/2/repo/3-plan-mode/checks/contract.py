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


# We define read_routes(): it returns a dict {"GET /orders": Route} for every route file in src/api/: who may call each route and who answers its errors.
def read_routes(shop: dict[str, str]) -> dict[str, Route]:
    # We keep app.js without its comments (code_of) in app, and start an empty dict, routes.
    app, routes = code_of(shop.get(APP, "")), {}

    # names_for() gives a pattern for the names app.js uses for middleware/error-handler.js.
    handler = names_for(app, "src/middleware/error-handler.js")

    # For each framework we search app.js for the line that hands errors to that handler: .use(...) on Express, .setErrorHandler(...) on Fastify.
    shared = {"express": re.search(rf"\.use\(\s*(?:{handler})", app), "fastify": re.search(rf"\.setErrorHandler\(\s*(?:{handler})", app)}

    # We go through every route file of the shop in name order (filter keeps the names is_route_file() accepts).
    for file in sorted(filter(is_route_file, shop)):
        # We keep the file's code without comments, and the framework app.js brings it in with, from used_by_app().
        code, framework = code_of(shop[file]), used_by_app(app, file)

        # We join every addHook(...) call of the file into one text: such a hook guards all routes of the file.
        everywhere = "".join(re.findall(r"addHook\([^;]*;", code))

        # We find where each route starts, in the short form (server.get("/orders")) or the long one (method:, url:), sorted by their place in the code.
        starts = sorted([*SHORT.finditer(code), *LONG.finditer(code)], key=lambda m: m.start())

        #   Good practice: before the model changes code, write down from the current code what each part must keep doing, so every phase can be checked against it.

        #   Bad practice: taking the promises from the model's own plan: the plan can miss what the code does today, so a phase that breaks a caller still looks done.

        # Step 6:

        # zip pairs each route's start with where the next route starts (or len(code) for the last), so each route gets its own piece of the file.
        for start, end in zip(starts, [m.start() for m in starts[1:]] + [len(code)]):
            # We cut that piece out: from just after the route's address to the next route.
            block = code[start.end():end]

            # HANDLER.search finds where the route's own code starts (async, function or (req ...).
            own_code = HANDLER.search(block)

            # The guards are the file's hooks plus everything between the address and the route's own code (the whole piece if none is found).
            guards = everywhere + block[:own_code.start() if own_code else len(block)]

            # The guards before the route's own code say who may call it: authenticate for signed-in customers, requireAdmin as well for staff.
            who = "anyone" if "authenticate" not in guards else "staff" if "requireAdmin" in guards else "signed-in customers"

            # ANSWERS_ITSELF looks for an error answer of the route's own in its piece, or in a helper above the file's first route.
            itself = ANSWERS_ITSELF.search(block) or ANSWERS_ITSELF.search(code[:starts[0].start()])

            # A route that writes an error answer itself has its own; otherwise the shared handler answers if app.js hands errors to it, else the framework does.
            errors = "own" if itself else "shared" if shared.get(framework) else "default"

            # The route's name is its method in capitals and its address, e.g. "GET /orders".
            name = f"{start[1].upper()} {start[2]}"

            # We keep a Route with all we found under that name.
            routes[name] = Route(name, file, framework, who, errors)

    # We return every route of the shop.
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


#   Good practice: accept each phase only when a check of the code passes, then move to the next; the model saying 'done' is not a result.

#   Bad practice: moving on as soon as the model reports a phase finished: a stray file change or a broken route turns up phases later, mixed in with new edits.

# We define check_phase(): it returns what is wrong after one phase; an empty list is the only way on to the next phase. With a wrapper, `moves` is False: the routes stay on Express.
def check_phase(old: dict[str, str], new: dict[str, str], phase: dict, moves: bool = True) -> list[str]:
    # Step 8:

    # We list every file whose text is not the same before and after (`|` joins the two sets of names, so added and removed files count too).
    changed = sorted(name for name in old.keys() | new.keys() if old.get(name) != new.get(name))

    # Each changed file that is not in the phase's "files" is a finding.
    found = [f"{name}: changed, but it isn't in this phase" for name in changed if name not in phase["files"]]

    # We read the routes of the shop as it is after the phase, with read_routes(new).
    routes = read_routes(new)

    # With a replacement (moves is True), every route of the phase's files must be on Fastify now; one still on Express is a finding.
    found += [f"{r.name}: still on Express" for r in routes.values() if moves and r.file in phase["files"] and r.framework == "express"]

    # broken_promises(read_routes(old), routes) compares each route with its promise from before; packages_missing(new) finds a package the code needs that package.json lacks.
    return found + broken_promises(read_routes(old), routes) + packages_missing(new)
