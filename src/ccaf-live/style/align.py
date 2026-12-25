"""Align the breakdown columns of a file as tightly as they go, and list the lines still over 76 characters."""
import re, sys
for path in sys.argv[1:]:
    L = open(path, encoding="utf-8").read().split("\n"); row = re.compile(r"^(\s*)#   (\S.*?\S|\S)\s{2,}(\S.*)$"); cont = re.compile(r"^\s*#\s{12,}(\S.*)$")
    i = 0
    while i < len(L):
        j, rows = i, []
        while j < len(L) and (m := row.match(L[j]) or (cont.match(L[j]) if rows else None)) and "practice:" not in L[j]:
            rows.append(m); j += 1
        if rows:
            w = max(len(m[2]) for m in rows if m.re is row) + 2; pad = rows[0][1]
            for k, m in enumerate(rows):
                L[i + k] = f"{pad}#   " + (m[2].ljust(w) + m[3] if m.re is row else " " * w + m[1])
        i = max(j, i + 1)
    open(path, "w", encoding="utf-8").write("\n".join(L))
    for n, l in enumerate(L, 1):
        if re.match(r"\s*#   (?!Good|Bad)", l) and len(l) > 76: print("long", path, n, len(l), l.strip())
