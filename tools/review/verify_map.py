"""Checks the finished review-map comment against git, on its own (it imports nothing of the map).

    python verify_map.py BASE HEAD COMMENT_FILE [--page PAGE_FILE] [--out RESULT_FILE]

1. Git's changed lines (git_changes): `git diff -U0` between BASE (its merge-base with HEAD) and
   HEAD, every .gd file: {(side, file, line): text}, side "-" for removed lines (old numbers),
   "+" for added.
2. The comment: above each code block that shows changed lines is a hidden marker,
   <!-- map-check [[side, file, first line, first row, count], ...] -->, saying which of the
   block's rows (counted from 0 after the opening ```) show which of git's lines.
3. verify fails when:
   not as in git  a marked row doesn't show git's text for that line (in a ```diff block also
                  its + / - sign); trailing spaces are ignored, as they don't show on the page
   out of order   within a block, one file's marked lines don't go down the file in order
   not in map     one of git's changed lines (blank ones left out) is marked in no block, or
                  a changed file isn't listed under Files with its new / modified / removed
   not on page    with --page (the comment as GitHub draws it): a code block of the comment
                  isn't on the page line for line, in order, as code, or a changed file isn't
                  on the page with its new / modified / removed
Every check reads only git, the comment and GitHub's page, so a bug in the map can't get past it.
"""
import argparse
import html
import json
import re
import subprocess
import sys

MARK = re.compile(r"^\s*<!-- map-check (.*) -->$")
FILE = re.compile(r"<!-- map-file (\S+) --><code>([^<]+)</code> (new|modified|removed)")
WORD = {"A": "new", "M": "modified", "D": "removed"}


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


def verify(base, head, comment, page=None):
    """([(file, line, rule, message)], how many changed lines git has): everything in the comment,
    and on the page when given, that doesn't match git."""
    changed, problems, marked = git_changes(base, head), [], set()
    lines, blocks, i = comment.split("\n"), [], 0

    # every ``` code block of the comment, top to bottom
    while i < len(lines):
        if not lines[i].strip().startswith("```"):
            i += 1
            continue
        fence = lines[i]
        indent = fence[:len(fence) - len(fence.lstrip())]
        end = next(k for k in range(i + 1, len(lines)) if lines[k] == indent + "```")
        rows = [r[len(indent):] for r in lines[i + 1:end]]
        blocks.append([r.rstrip() for r in rows])

        # its marked rows must show git's lines, with git's text and sign, down the file in order
        m = MARK.match(lines[i - 1]) if i else None
        claims = sorted((row + k, side, path, first + k) for side, path, first, row, count
                        in json.loads(m.group(1)) for k in range(count)) if m else []
        last = {}
        for row, side, path, n in claims:
            if row >= len(rows):
                continue                                        # not in the block: left unmarked
            shown = rows[row]
            sign, text = (shown[:2], shown[2:]) if fence.strip() == "```diff" else (side + " ", shown)
            want = changed.get((side, path, n))
            if want is None or sign != side + " " or text.rstrip() != want.rstrip():
                problems.append((path, n, "not as in git", f"the map shows `{shown.strip()}` where git's "
                                 f"diff has `{side} {(want or '(no changed line)').strip()}`"))
            if last.get((side, path), 0) >= n:
                problems.append((path, n, "out of order", "shown above a line that comes before it"))
            last[(side, path)] = n
            marked.add((side, path, n))
        i = end + 1

    # every changed line git has (blank ones left out) must be marked somewhere
    for (side, path, n), text in sorted(changed.items()):
        if text.strip() and (side, path, n) not in marked:
            word = "removed" if side == "-" else "added"
            problems.append((path, n, "not in map", f"this {word} line isn't shown in the review map"))

    # every changed file must be in Files with its new / modified / removed
    listed = FILE.findall(comment)
    named = {path: (name, word) for path, name, word in listed}
    for status, path in (l.split("\t", 1) for l in git("diff", "--name-status", "--no-renames", base, head).splitlines()):
        if named.get(path) != (path.split("/")[-1], WORD[status[0]]):
            problems.append((path, 1, "not in map", f"this changed file isn't listed under Files as {WORD[status[0]]}"))

    if page is not None:
        # on the page as GitHub draws it: every code block line for line, in order, and every file
        drawn = [html.unescape(re.sub(r"<[^>]+>", "", b)).rstrip("\n").split("\n")
                 for b in re.findall(r"<pre[^>]*>(.*?)</pre>", page, re.S)]
        for k, block in enumerate(blocks):
            if k >= len(drawn) or [l.rstrip() for l in drawn[k]] != block:
                first = next((l for l in block if l.strip()), "")
                problems.append(("page", k + 1, "not on page", f"code block {k + 1} (`{first.strip()}`) isn't on the "
                                 "page line for line"))
                if len(drawn) != len(blocks):
                    break                   # blocks missing or merged: the ones after it are shifted too
        if len(drawn) != len(blocks):
            problems.append(("page", 1, "not on page", f"the page has {len(drawn)} code blocks; the comment has {len(blocks)}"))
        for path, name, word in listed:
            if not re.search(rf"<code[^>]*>{re.escape(html.escape(name))}</code> {word}\b", page):
                problems.append((path, 1, "not on page", f"`{name}` {word} isn't in Files on the page"))

    return problems, len([t for t in changed.values() if t.strip()])


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("base")
    ap.add_argument("head")
    ap.add_argument("comment")
    ap.add_argument("--page", help="the comment as GitHub draws it (HTML from GitHub's Markdown renderer)")
    ap.add_argument("--out", help="where to write the result, as Markdown")
    a = ap.parse_args()
    with open(a.comment, encoding="utf-8") as f:
        comment = f.read()
    page = None
    if a.page:
        with open(a.page, encoding="utf-8") as f:
            page = f.read()
    problems, total = verify(git("merge-base", a.base, a.head).strip(), a.head, comment, page)
    if problems:
        result = [f"### ❌ {len(problems)} problem(s) found by verify_map.py: the map doesn't match git"]
        result += [f"- **{rule}** · {path}:{n} · {msg}" for path, n, rule, msg in problems]
    else:
        result = [f"### ✅ verify_map.py: all {total} changed line(s) are in this comment as in git"
                  + (", and every code block and file is on the page as GitHub draws it" if a.page else "")]
    if a.out:
        with open(a.out, "w", encoding="utf-8") as f:
            f.write("\n".join(result) + "\n")
    sys.stdout.reconfigure(encoding="utf-8")
    print("\n".join(result))
    sys.exit(1 if problems else 0)
