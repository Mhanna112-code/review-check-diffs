"""Checks the posted review-map comment against git, on its own (it imports nothing of the map).

    python verify_map.py BASE HEAD COMMENT_FILE [--out RESULT_FILE]

1. git_changes: every changed .gd line in `git diff -U0` between BASE (its merge-base with HEAD)
   and HEAD: {(side, file, line): text}, side "-" for removed lines (old numbers), "+" for added.
2. verify: every changed line the comment shows. Above each code block that shows changed lines
   is a hidden marker, <!-- map-check [[side, file, first line, first row, count], ...] -->,
   saying which of the block's rows (counted from 0 after the opening ```) show which line. The
   line number comes from the marker; the sign and text come from the row itself.
   Code moved unchanged isn't drawn: a marker <!-- map-moved [old file, new file, [[old line,
   new line], ...]] --> pairs each moved line (blank ones left out) with where it is now. Both
   lines of a pair go into the set with git's text, and must be the same text:
   moved changed  a pair whose old and new lines differ in git, or that git doesn't have
   A new thing's code isn't drawn either: a marker <!-- map-new [file, [line, ...]] --> names the
   lines git adds for it (blank ones left out). Each goes into the set with git's text:
   not added    a named line git doesn't add
3. Fails when the two sets of (side, file, line, text) differ (blank lines and spaces at the end
   of a line left out):
   not in map   a line git has that the comment doesn't show (or shows differently)
   not in git   a line the comment shows that git doesn't have (or has differently)
   out of order within a block, one file's lines don't go down the file in order,
                or moved lines are paired out of their order in either file
"""
import argparse
import json
import re
import subprocess
import sys

MARK = re.compile(r"^\s*<!-- map-check (.*) -->$")
MOVED = re.compile(r"<!-- map-moved (.*?) -->")
NEW = re.compile(r"<!-- map-new (.*?) -->")


def git(*args):
    return subprocess.run(["git", *args], capture_output=True, text=True, encoding="utf-8", check=True).stdout


def git_changes(base, head):
    """{(side, file, line): text} of every changed .gd line, read hunk by hunk with git's counts."""
    out, old_path, new_path, left = {}, None, None, 0
    for l in git("diff", "-U0", "--no-renames", "--no-color", "--no-ext-diff", base, head, "--", "*.gd").split("\n"):
        if left and l[:1] in ("-", "+"):                  # inside a hunk: a changed line
            side = l[0]
            path, n = (old_path, o) if side == "-" else (new_path, h)
            out[(side, path, n)] = l[1:]
            o, h = (o + 1, h) if side == "-" else (o, h + 1)
            left -= 1
        elif l.startswith("--- "):
            old_path = l[6:] if l != "--- /dev/null" else None
        elif l.startswith("+++ "):
            new_path = l[6:] if l != "+++ /dev/null" else None
        elif l.startswith("@@"):
            m = re.match(r"@@ -(\d+)(?:,(\d+))? \+(\d+)(?:,(\d+))? @@", l)
            o, h = int(m.group(1)), int(m.group(3))
            left = int(m.group(2) or 1) + int(m.group(4) or 1)      # how many changed lines follow
    return out


def verify(base, head, comment, notes=None):
    """([(file, line, rule, message)], how many changed lines git has): the comment's changed lines
    against git's, and their order. notes: a dict to get the two printouts as lines, "sets" (git_lines
    beside map_lines) and "markers" (each marker m and the rows it names); without it, the sets are
    printed."""
    git_lines = {(side, path, n, text.rstrip()) for (side, path, n), text in git_changes(base, head).items()
                 if text.strip()}
    map_lines, problems, markers = set(), [], []
    lines = comment.split("\n")
    changes = git_changes(base, head)
    for l in lines:
        for mv in MOVED.finditer(l):
            old_path, new_path, pairs = json.loads(mv.group(1))
            for k, (o, n) in enumerate(pairs):
                was, now = changes.get(("-", old_path, o)), changes.get(("+", new_path, n))
                if was is None or now is None or was.rstrip() != now.rstrip() or not was.strip():
                    problems.append((new_path, n, "moved changed", f"the map says {old_path}:{o} moved unchanged "
                                     f"to {new_path}:{n}; git has `{was}` before and `{now}` after"))
                    continue
                if k and (o <= pairs[k - 1][0] or n <= pairs[k - 1][1]):
                    problems.append((new_path, n, "out of order", "moved lines paired out of their order"))
                map_lines.add(("-", old_path, o, was.rstrip()))
                map_lines.add(("+", new_path, n, now.rstrip()))
        for nw in NEW.finditer(l):
            path, nums = json.loads(nw.group(1))
            for k, n in enumerate(nums):
                now = changes.get(("+", path, n))
                if now is None or not now.strip():
                    problems.append((path, n, "not added", f"the map says {path}:{n} is a line of a new thing; "
                                     "git's diff doesn't add it"))
                    continue
                if k and n <= nums[k - 1]:
                    problems.append((path, n, "out of order", "a new thing's lines named out of their order"))
                map_lines.add(("+", path, n, now.rstrip()))
    for i, l in enumerate(lines):
        m = MARK.match(l)
        if not m:
            continue
        fence = lines[i + 1]                                     # the block under the marker
        indent = fence[:len(fence) - len(fence.lstrip())]
        end = next(k for k in range(i + 2, len(lines)) if lines[k] == indent + "```")
        rows = [r[len(indent):] for r in lines[i + 2:end]]
        last = {}
        claims = sorted((row + k, side, path, first + k) for side, path, first, row, count
                        in json.loads(m.group(1)) for k in range(count))
        markers.append(marker_notes(len(markers) + 1, i, m, fence, indent, end, rows, claims))
        if fence.strip() == "```diff":                           # a + / - row the marker doesn't name
            named = {row for row, *_ in claims}
            for row, shown in enumerate(rows):
                if row not in named and shown[:2] in ("+ ", "- ") and shown[2:].strip():
                    problems.append((claims[0][2], claims[0][3], "not in git", f"the map shows `{shown.strip()}` "
                                     f"(row {row} of this block) as a changed line, but no line of git's diff is behind it"))
        for row, side, path, n in claims:
            if row >= len(rows):
                continue
            shown = rows[row]
            if fence.strip() == "```diff":                       # the sign as shown, then the text
                map_lines.add((shown[:1], path, n, shown[2:].rstrip()))
            else:                                                # code shown without signs (moved code)
                map_lines.add((side, path, n, shown.rstrip()))
            if last.get((side, path), 0) >= n:
                problems.append((path, n, "out of order", "shown above a line that comes before it"))
            last[(side, path)] = n

    # the two sets the check compares, side by side so they can be vetted: one row per
    # (side, file, line); "(missing)" where a set has no such line, ❌ where the two differ
    sets = [f"git_lines: git diff {base[:7]}..{git('rev-parse', '--short', head).strip()}, "
            "changed .gd lines, blank ones left out",
            "map_lines: the rows the map's markers name, with the sign and text shown in each row"]
    for side, path, n in sorted({(s, p, k) for s, p, k, _ in git_lines | map_lines},
                                key=lambda x: (x[1], x[2], x[0] != "-")):
        g = [t for s, p, k, t in git_lines if (s, p, k) == (side, path, n)]
        m = sorted(t for s, p, k, t in map_lines if (s, p, k) == (side, path, n))
        mark = "✅" if g == m else "❌"
        sets.append(f"{mark} {side} {path}:{n}   git: {repr(g[0]) if g else '(missing)'}   "
                    f"map: {', '.join(map(repr, m)) if m else '(missing)'}")
    if notes is None:
        print("\n".join(sets))
    else:
        notes["sets"] = sets
        notes["markers"] = [line for one in markers for line in one] or ["no markers found in the comment"]

    if map_lines != git_lines:
        for side, path, n, text in sorted(git_lines - map_lines):
            problems.append((path, n, "not in map", f"git has `{side} {text.strip()}`; the map doesn't show it"))
        for side, path, n, text in sorted(map_lines - git_lines):
            problems.append((path, n, "not in git", f"the map shows `{side} {text.strip()}`; git doesn't have it"))
    return problems, len(git_lines)


def marker_notes(number, i, m, fence, indent, end, rows, claims):
    """verify's variables for one marker, as it had them (line numbers counted from 0, like i)."""
    notes = [f"marker {number}",
             f"  i            = {i}   (the comment's line holding the marker)",
             f"  m.group(0)   = {m.group(0)!r}",
             f"  m.group(1)   = {m.group(1)!r}",
             f"  fence        = {fence!r}   (line i + 1 = {i + 1})",
             f"  indent       = {indent!r}",
             f"  end          = {end}   (the closing fence's line)",
             f"  rows         = lines {i + 2}..{end - 1} with the indent cut off, {len(rows)} row(s):"]
    notes += [f"    rows[{row}] = {shown!r}" for row, shown in enumerate(rows)]
    notes.append(f"  json.loads(m.group(1)) = {json.loads(m.group(1))}")
    notes.append(f"  claims       = (row, side, path, line), {len(claims)} claim(s), sorted by row:")
    last = {}
    for row, side, path, n in claims:
        before = last.get((side, path), 0)
        notes.append(f"    {(row, side, path, n)}   last[{(side, path)!r}] was {before}"
                     f"{' → out of order' if before >= n else ''}")
        last[(side, path)] = n
    return notes + [""]


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("base")
    ap.add_argument("head")
    ap.add_argument("comment")
    ap.add_argument("--out", help="where to write the result, as Markdown")
    ap.add_argument("--sets", help="where to write git_lines beside map_lines (else they're printed)")
    ap.add_argument("--markers", help="where to write each marker m and the rows it names")
    a = ap.parse_args()
    sys.stdout.reconfigure(encoding="utf-8")
    notes = {}
    with open(a.comment, encoding="utf-8") as f:
        problems, total = verify(git("merge-base", a.base, a.head).strip(), a.head, f.read(), notes)
    for path, key in ((a.sets, "sets"), (a.markers, "markers")):
        if path:
            with open(path, "w", encoding="utf-8") as f:
                f.write("\n".join(notes[key]) + "\n")
    if not a.sets:
        print("\n".join(notes["sets"]))
    if problems:
        result = [f"### ❌ {len(problems)} problem(s) found by verify_map.py: the map doesn't match git"]
        result += [f"- **{rule}** · {path}:{n} · {msg}" for path, n, rule, msg in problems]
    else:
        result = [f"### ✅ verify_map.py: the map shows exactly git's {total} changed line(s), in order"]
    if a.out:
        with open(a.out, "w", encoding="utf-8") as f:
            f.write("\n".join(result) + "\n")
    print("\n".join(result))
    sys.exit(1 if problems else 0)
