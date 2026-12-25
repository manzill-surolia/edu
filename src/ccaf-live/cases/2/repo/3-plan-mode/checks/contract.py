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


# read_routes(): reads every route file of the shop and says, for each route, who may call it and who answers its errors.
#   def read_routes(...)  makes a function with this name; check_phase(),
#                         session/migrate.py and plan_file.py run it
#   shop: dict[str, str]  input: each file's path -> its text,
#                         "src/api/orders.js" -> "const express = ..."
#   -> dict[str, Route]   returns each route's name -> its Route,
#                         "GET /orders" -> Route("GET /orders", ...)
def read_routes(shop: dict[str, str]) -> dict[str, Route]:
    # We take the text of app.js from the shop, or "" when the shop has no app.js.
    app_text = shop.get(APP, "")

    # code_of() leaves out the comments: a line that is commented out guards nothing.
    app = code_of(app_text)

    # We start an empty dict, routes: each route's name will lead to its Route.
    routes = {}

    # names_for() gives a pattern for the names app.js uses for middleware/error-handler.js.
    handler = names_for(app, "src/middleware/error-handler.js")

    # For each framework we search app.js for the line that hands errors to that handler; re.search gives a match, or None when there is none.
    #   "express": re.search(...)  .use(errorHandler) on Express
    #   "fastify": re.search(...)  .setErrorHandler(errorHandler) on Fastify
    shared = {"express": re.search(rf"\.use\(\s*(?:{handler})", app), "fastify": re.search(rf"\.setErrorHandler\(\s*(?:{handler})", app)}

    # We go through every route file of the shop in name order.
    #   filter(is_route_file, shop)  the paths is_route_file() accepts:
    #                                "src/api/auth.js", not a .test.js
    #   sorted(...)                  in name order: auth.js, cart.js, ...
    for file in sorted(filter(is_route_file, shop)):
        # We keep the file's code without its comments, with code_of().
        code = code_of(shop[file])

        # used_by_app() says which framework app.js brings the file in with: "express", "fastify", or "nothing".
        framework = used_by_app(app, file)

        # We join every addHook(...) call of the file into one text, with re.findall and "".join: such a hook guards all routes of the file.
        #   re.findall(...)  each addHook(...); call of the file, as a list
        #   "".join(...)     those calls in one text
        everywhere = "".join(re.findall(r"addHook\([^;]*;", code))

        # We find where each route starts, in the short form or the long one, sorted by their place in the code.
        #   SHORT.finditer(code)  server.get("/orders", ...
        #   LONG.finditer(code)   method: "GET", url: "/orders"
        #   [*..., *...]          one list with the matches of both
        #   key=lambda m: ...     sorts by m.start(), where a match starts
        starts = sorted([*SHORT.finditer(code), *LONG.finditer(code)], key=lambda m: m.start())

        #   Good practice: before the model changes code, write down from the current code what each part must keep doing, so every phase can be checked against it.

        #   Bad practice: taking the promises from the model's own plan: the plan can miss what the code does today, so a phase that breaks a caller still looks done.

        # Step 6:

        # We pair each route's start with where the next route starts (len(code) for the last), so each route gets its own piece of the file.
        #   [m.start() for m in starts[1:]]  where the 2nd, 3rd, ... start
        #   + [len(code)]                    and the end of the file
        #   zip(starts, ...)                 pairs each start with its end
        for start, end in zip(starts, [m.start() for m in starts[1:]] + [len(code)]):
            # We cut that piece out: from just after the route's address to the next route.
            block = code[start.end():end]

            # HANDLER.search finds where the route's own code starts (async, function or (req ...), or gives None.
            own_code = HANDLER.search(block)

            # If the route's own code is found, the guards end where it starts.
            if own_code:
                # We keep the place where the route's own code starts.
                guards_end = own_code.start()
            else:
                # The route's own code wasn't found, so the whole piece counts: a guard we can't place is still looked at.
                guards_end = len(block)

            # The guards are the file's hooks plus the piece between the address and guards_end.
            guards = everywhere + block[:guards_end]

            # The guards say who may call the route; with no authenticate in them, anyone may.
            if "authenticate" not in guards:
                # We note "anyone".
                who = "anyone"
            elif "requireAdmin" in guards:
                # authenticate and requireAdmin: only staff may call it.
                who = "staff"
            else:
                # authenticate alone: signed-in customers may call it.
                who = "signed-in customers"

            # We look for an error answer of the route's own, in its piece, or else in a helper above the file's first route.
            #   ANSWERS_ITSELF.search(block)  an answer in the route's piece
            #   or                            if none, we look further:
            #   code[:starts[0].start()]      the code above the first route
            itself = ANSWERS_ITSELF.search(block) or ANSWERS_ITSELF.search(code[:starts[0].start()])

            # A route that writes an error answer itself answers its own errors.
            if itself:
                # We note "own".
                errors = "own"
            elif shared.get(framework):
                # app.js hands this framework's errors to the shared handler, so it answers them.
                errors = "shared"
            else:
                # Nobody else answers them, so the framework does, in its own words.
                errors = "default"

            # The route's name is its method in capitals and its address, e.g. "GET /orders".
            #   start[1].upper()  the method: "get" becomes "GET"
            #   start[2]          the address: "/orders"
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

# check_phase(): lists what is wrong after one phase; an empty list is the only way on to the next phase.
#   def check_phase(...)  makes a function with this name; migrate() in
#                         session/migrate.py runs it after phase 1
#   old: dict[str, str]   input: the shop's files before the phase
#   new: dict[str, str]   input: the same files after it
#   phase: dict           input: the plan's phase, {"name": "Sign-in and
#                         profiles, ...", "files": [...], "tests": [...]}
#   moves: bool = True    input: True when the plan replaces Express;
#                         with a wrapper, False: the routes stay on it
#   -> list[str]          returns the findings, "src/lib/db.js: changed,
#                         but it isn't in this phase"
def check_phase(old: dict[str, str], new: dict[str, str], phase: dict, moves: bool = True) -> list[str]:
    # Step 8:

    # We take every file name from before and after (`|` joins the two sets of names), so added and removed files count too.
    all_names = old.keys() | new.keys()

    # We start an empty list for the files whose text is not the same before and after.
    differing = []

    # We go through every name.
    for name in all_names:
        # If the text before differs from the text after (.get gives None for a file that isn't there), the file changed.
        if old.get(name) != new.get(name):
            # We add its name to differing.
            differing.append(name)

    # We put the changed files in name order, with sorted().
    changed = sorted(differing)

    # We start the findings with an empty list.
    found = []

    # We go through the changed files.
    for name in changed:
        # The mistake we catch: the model changed a file the phase doesn't list. Only the phase's "files" may change.
        if name not in phase["files"]:
            # We add a finding for that file.
            found.append(f"{name}: changed, but it isn't in this phase")

    # We read the routes of the shop as it is after the phase, with read_routes(new).
    routes = read_routes(new)

    # We go through every route after the phase.
    for route in routes.values():
        # With a replacement (moves is True), a route of the phase's files that is still on Express didn't move.
        if moves and route.file in phase["files"] and route.framework == "express":
            # We add a finding for that route.
            found.append(f"{route.name}: still on Express")

    # We read the routes as they were before the phase, with read_routes(old): those are the promises.
    routes_before = read_routes(old)

    # broken_promises() compares each route with its promise from before and lists what a caller would notice.
    broken = broken_promises(routes_before, routes)

    # packages_missing(new) finds a package the code needs that package.json lacks.
    missing = packages_missing(new)

    # We return all findings in one list: the phase's own, the broken promises, the missing packages.
    return found + broken + missing
