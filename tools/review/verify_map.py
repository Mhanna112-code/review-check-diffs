"""Checks the finished review-map comment against git, on its own (it imports nothing of the map).

    python verify_map.py BASE HEAD COMMENT_FILE [--page PAGE_FILE] [--out RESULT_FILE]

1. Git's changed lines: `git diff -U0` between BASE (its merge-base with HEAD) and HEAD, every
   .gd file: {(side, file, line): text}, side "-" for removed lines (old numbers), "+" for added.
2. The comment: above each code block that shows changed lines is a hidden marker,
   <!-- map-check [[side, file, first line, first row, count], ...] -->, saying which of the
   block's rows (counted from 0 after the opening ```) show which of git's lines.
3. Fails when:
   not as in git  a marked row doesn't show git's text for that line (in a ```diff block also
                  its + / - sign); trailing spaces are ignored, as they don't show on the page
   out of order   within a block, one file's marked lines don't go down the file in order
   not in map     one of git's changed lines (blank ones left out) is marked in no block, or
                  a changed file isn't listed under Files with its new / modified / removed
4. With --page (the comment as GitHub draws it, from GitHub's own Markdown renderer), also fails:
   not on page    a code block of the comment isn't on the page line for line (in order, as
                  code), or a changed file isn't on the page with its new / modified / removed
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


def check(base, head, comment):
    """[(file, line, rule, message)]: everything in the comment that doesn't match git."""
    changed, problems, marked = git_changes(base, head), [], set()
    lines = comment.split("\n")
    for i, l in enumerate(lines):
        m = MARK.match(l)
        if not m:
            continue
        fence = lines[i + 1]
        indent, is_diff = fence[:len(fence) - len(fence.lstrip())], fence.strip() == "```diff"
        end = next(k for k in range(i + 2, len(lines)) if lines[k] == indent + "```")
        rows = [r[len(indent):] for r in lines[i + 2:end]]
        claims = sorted((row + k, side, path, first + k) for side, path, first, row, count
                        in json.loads(m.group(1)) for k in range(count))
        last = {}
        for row, side, path, n in claims:                       # top to bottom
            if row >= len(rows):
                continue                                        # not in the block: left unmarked
            shown = rows[row]
            sign, text = (shown[:2], shown[2:]) if is_diff else (side + " ", shown)
            want = changed.get((side, path, n))
            if want is None or sign != side + " " or text.rstrip() != want.rstrip():
                problems.append((path, n, "not as in git", f"the map shows `{shown.strip()}` where git's "
                                 f"diff has `{side} {(want or '(no changed line)').strip()}`"))
            if last.get((side, path), 0) >= n:
                problems.append((path, n, "out of order", "shown above a line that comes before it"))
            last[(side, path)] = n
            marked.add((side, path, n))
    for (side, path, n), text in sorted(changed.items()):
        if text.strip() and (side, path, n) not in marked:
            word = "removed" if side == "-" else "added"
            problems.append((path, n, "not in map", f"this {word} line isn't shown in the review map"))
    listed = {path: (name, word) for path, name, word in FILE.findall(comment)}
    for status, path in (l.split("\t", 1) for l in git("diff", "--name-status", "--no-renames", base, head).splitlines()):
        if listed.get(path) != (path.split("/")[-1], WORD[status[0]]):
            problems.append((path, 1, "not in map", f"this changed file isn't listed under Files as {WORD[status[0]]}"))
    return problems, len([t for t in changed.values() if t.strip()])


def text_blocks(comment):
    """Every ``` code block in the comment text: its lines, the block's indentation removed."""
    out, lines, i = [], comment.split("\n"), 0
    while i < len(lines):
        if lines[i].strip().startswith("```"):
            indent = lines[i][:len(lines[i]) - len(lines[i].lstrip())]
            end = next(k for k in range(i + 1, len(lines)) if lines[k] == indent + "```")
            out.append([r[len(indent):].rstrip() for r in lines[i + 1:end]])
            i = end
        i += 1
    return out


def page_blocks(page):
    """Every code block on the page as GitHub draws it: its lines, as text."""
    return [html.unescape(re.sub(r"<[^>]+>", "", b)).rstrip("\n").split("\n")
            for b in re.findall(r"<pre[^>]*>(.*?)</pre>", page, re.S)]


def check_page(comment, page):
    """[(file, line, rule, message)]: what of the comment's code blocks and files isn't on the page."""
    problems, want, got = [], text_blocks(comment), page_blocks(page)
    for k, block in enumerate(want):
        drawn = [l.rstrip() for l in got[k]] if k < len(got) else None
        if drawn != block:
            first = next((l for l in block if l.strip()), "")
            problems.append(("page", k + 1, "not on page", f"code block {k + 1} (`{first.strip()}`) isn't on the "
                             "page line for line"))
            if len(got) != len(want):
                break                       # blocks missing or merged: the ones after it are shifted too
    if len(got) != len(want):
        problems.append(("page", 1, "not on page", f"the page has {len(got)} code blocks; the comment has {len(want)}"))
    for path, name, word in FILE.findall(comment):
        if not re.search(rf"<code[^>]*>{re.escape(html.escape(name))}</code> {word}\b", page):
            problems.append((path, 1, "not on page", f"`{name}` {word} isn't in Files on the page"))
    return problems


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("base")
    ap.add_argument("head")
    ap.add_argument("comment")
    ap.add_argument("--page", help="the comment as GitHub draws it (HTML from GitHub's Markdown renderer)")
    ap.add_argument("--out", help="where to write the result, as Markdown")
    a = ap.parse_args()
    base = git("merge-base", a.base, a.head).strip()
    with open(a.comment, encoding="utf-8") as f:
        comment = f.read()
    problems, total = check(base, a.head, comment)
    if a.page:
        with open(a.page, encoding="utf-8") as f:
            problems += check_page(comment, f.read())
    if problems:
        text = [f"### ❌ {len(problems)} problem(s) found by verify_map.py: the map doesn't match git"]
        text += [f"- **{rule}** · {path}:{n} · {msg}" for path, n, rule, msg in problems]
    else:
        text = [f"### ✅ verify_map.py: all {total} changed line(s) are in this comment as in git"
                + (", and every code block and file is on the page as GitHub draws it" if a.page else "")]
    if a.out:
        with open(a.out, "w", encoding="utf-8") as f:
            f.write("\n".join(text) + "\n")
    sys.stdout.reconfigure(encoding="utf-8")
    print("\n".join(text))
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
