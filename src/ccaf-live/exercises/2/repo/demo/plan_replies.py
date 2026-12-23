"""
For workflow/plan_or_direct.py: what scripted Claude does with each task, directly and with a plan first.

The edits are real and are applied to a copy of the app in memory. WHICH files the direct run edits is scripted, to
show the failure to look for. It says nothing about how often real Claude does that.
"""

from claude_env import reply, text, tool_use


def edits(*changes: tuple[str, str, str]):
    return reply("tool_use", *[tool_use(f"e{i}", "Edit", {"file_path": f, "old_string": old, "new_string": new})
                               for i, (f, old, new) in enumerate(changes)])


def say(words: str):
    return reply("end_turn", text(words))


NIGHTS, API, UI = "src/lib/nights.ts", "src/api/bookings.ts", "src/ui/BookingForm.tsx"
FIX = edits((NIGHTS, "'days') + 1;", "'days');"))
FIRST_FILES = [(NIGHTS, "import moment from 'moment';", "import { differenceInCalendarDays, parseISO } from 'date-fns';"),
               (NIGHTS, "moment(leave).diff(moment(arrive), 'days')", "differenceInCalendarDays(parseISO(leave), parseISO(arrive))"),
               ("package.json", '"moment": "^2.30.1"', '"date-fns": "^4.1.0"')]
OTHER_FILES = [(API, "import moment from 'moment';", "import { isBefore, parseISO, startOfToday } from 'date-fns';"),
               (API, "moment(arrive).isBefore(moment(), 'day')", "isBefore(parseISO(arrive), startOfToday())"),
               (UI, "import moment from 'moment';", "import { format, parseISO } from 'date-fns';"),
               (UI, "moment(arrive).format('ddd D MMM')", "format(parseISO(arrive), 'EEE d MMM')"),
               (UI, "moment(leave).format('ddd D MMM')", "format(parseISO(leave), 'EEE d MMM')")]


def waitlist(rule: str, code: str):
    body = f"// {rule}\nexport type Waiting = {{ email: string; pitch: string; since: string }};\n{code}\n"
    return reply("tool_use", tool_use("w1", "Write", {"file_path": "src/lib/waitlist.ts", "content": body}))


EVERYONE = ("Tell everyone, first to book gets it.", "export const toTell = (list: Waiting[]) => list;")
HOLD = ("Hold it 24 hours for the first person.",
        "export const HOLD_HOURS = 24;\nexport const toTell = (list: Waiting[]) => list.slice(0, 1);")
SCRIPTS = {
    "bug fix": {"direct": [FIX, say("Removed the extra night.")],
                "plan": [FIX, say("Plan: remove the + 1 in nights.ts.")],
                "build": [FIX, say("Removed the extra night.")], "approval": "Approved."},
    "migration": {"direct": [edits(*FIRST_FILES), say("Replaced moment with date-fns.")],
                  "plan": [reply("tool_use", tool_use("g1", "Grep", {"pattern": "moment"})),
                           say("Plan: 4 files. Format 'ddd D' becomes 'EEE d'.")],
                  "build": [edits(*FIRST_FILES, *OTHER_FILES), say("All 4 files use date-fns.")], "approval": "Approved."},
    "feature": {"direct": [waitlist(*EVERYONE), say("Added the start of a waiting list.")],
                "plan": [reply("tool_use", tool_use("g1", "Grep", {"pattern": "createBooking"})),
                         say("Options: tell everyone, or hold it 24 hours. Which?")],
                "build": [waitlist(*HOLD), say("Added the start of a waiting list, with a 24-hour hold.")],
                "approval": "Hold it for the first person."},
}
