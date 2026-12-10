"""Checks the posted review-map comment against git, on its own (it imports nothing of the map).

    python verify_map.py BASE HEAD COMMENT_FILE [--out RESULT_FILE]

1. git_changes: every changed .gd line in `git diff -U0` between BASE (its merge-base with HEAD)
   and HEAD: {(side, file, line): text}, side "-" for removed lines (old numbers), "+" for added.
2. verify: every changed line the comment shows. Above each code block that shows changed lines
   is a hidden marker, <!-- map-check [[side, file, first line, first row, count], ...] -->,
   saying which of the block's rows (counted from 0 after the opening ```) show which line. The
   line number comes from the marker; the sign and text come from the row itself.
3. Fails when the two sets of (side, file, line, text) differ (blank lines and spaces at the end
   of a line left out):
   not in map   a line git has that the comment doesn't show (or shows differently)
   not in git   a line the comment shows that git doesn't have (or has differently)
   out of order within a block, one file's lines don't go down the file in order
"""
import argparse
import json
import re
import subprocess
import sys

MARK = re.compile(r"^\s*<!-- map-check (.*) -->$")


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


def verify(base, head, comment):
    """([(file, line, rule, message)], how many changed lines git has): the comment's changed lines
    against git's, and their order."""
    git_lines = {(side, path, n, text.rstrip()) for (side, path, n), text in git_changes(base, head).items()
                 if text.strip()}
    map_lines, problems = set(), []
    lines = comment.split("\n")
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

    # the two sets the check compares, printed side by side so they can be vetted: one row per
    # (side, file, line); "(missing)" where a set has no such line, ❌ where the two differ
    print(f"git_lines: git diff {base[:7]}..{git('rev-parse', '--short', head).strip()}, "
          "changed .gd lines, blank ones left out")
    print("map_lines: the rows the map's markers name, with the sign and text shown in each row")
    for side, path, n in sorted({(s, p, k) for s, p, k, _ in git_lines | map_lines},
                                key=lambda x: (x[1], x[2], x[0] != "-")):
        g = [t for s, p, k, t in git_lines if (s, p, k) == (side, path, n)]
        m = sorted(t for s, p, k, t in map_lines if (s, p, k) == (side, path, n))
        mark = "✅" if g == m else "❌"
        print(f"{mark} {side} {path}:{n}   git: {repr(g[0]) if g else '(missing)'}   "
              f"map: {', '.join(map(repr, m)) if m else '(missing)'}")

    if map_lines != git_lines:
        for side, path, n, text in sorted(git_lines - map_lines):
            problems.append((path, n, "not in map", f"git has `{side} {text.strip()}`; the map doesn't show it"))
        for side, path, n, text in sorted(map_lines - git_lines):
            problems.append((path, n, "not in git", f"the map shows `{side} {text.strip()}`; git doesn't have it"))
    return problems, len(git_lines)


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("base")
    ap.add_argument("head")
    ap.add_argument("comment")
    ap.add_argument("--out", help="where to write the result, as Markdown")
    a = ap.parse_args()
    sys.stdout.reconfigure(encoding="utf-8")
    with open(a.comment, encoding="utf-8") as f:
        problems, total = verify(git("merge-base", a.base, a.head).strip(), a.head, f.read())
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
