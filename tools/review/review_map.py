"""The review map for a Godot project's pull request: what changed, and where.

Reads two commits with git (review.py's parser and its matching of old and new) and never
writes to the repo. Prints the map part of the comment (--out) and exits 1 when the map
itself fails. The rules (unused, still used, same name, ...) are review.py; this file never
runs them.

Fails:
  not in map     a changed .gd line in git's own diff (blank lines left out) that no entry of the
                 map shows, or a changed file missing from Files: the map is checked against git
  not as in git  a changed line the map draws with different text from git's diff (the map's
                 + / - marks come from git's diff too)
  wrong link     a link to a file line (in the PR's version, or the version before it for
                 removed code) where git has different text from what the map shows there

Shows:
  Files    a folder tree of the files the PR touched (new / modified / removed). Under a file,
           its new, modified and removed functions and variables (not code that only moved), each
           a closed toggle with a count, each name tagged and linked, with the same checkbox as its
           entry in Changes (ticking one ticks both). Under a file code moved out of unchanged, just "Moved to <file>": the moved
           lines aren't drawn; a hidden marker pairs each with where it is now, for verify_map.py
  Changes  every changed (new / modified / removed) thing: under each changed function that
           names it directly (not in a string), or on its own when none does. Only functions
           have things under them; other users (a variable, a string, a scene) are listed
           in the entry as "Also used by", each linked. Unchanged things are never shown
           (VS Code has the call tree). Each entry: a checkbox, its name, its tag, its place,
           its whole code with changed lines marked (+ / -), "Code now" for a modified function,
           then the changed things it uses in two toggles, Variables and Functions, each entry
           the same shape. A comment or ## change counts as a change. A name declared again in
           one file is its own entry; changed lines outside every function and member (extends,
           class_name, file comments) are one entry per file.
           Each checkbox has a hidden tick ID from its code: --ticked (the comment before this
           run) keeps a tick while the code is the same, on every copy of the entry.
"""
import argparse
import hashlib
import html
import json
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from review import VALUE_KINDS, Project, Review, git, snapshot  # noqa: E402  (the parser and matching)


class ReviewMap(Review):
    """Review's matching of old and new (status, old, moved_out, removed), drawn as a map.
    Never calls Review.check(): the rules are review.py's alone."""

    def __init__(self, base, head, touched, link=None, diff=None):
        super().__init__(base, head, touched, link)
        self.diff = diff or {}  # path -> {"-": {base line: text}, "+": {head line: text}} from git diff
        self.shown = {"-": {}, "+": {}}   # (path, line) -> the text the map shows for that line
        self.files_shown = set()
        self.link_base = None   # the same link base for the version before the PR
        self.links = []         # ("-"/"+", path, line, the text that line must have): every file link drawn
        self.revs = {}          # "-" / "+": the commits the links point into
        self.again = set()      # id() of second declarations of a name in one file, new in this PR
        self.ticked = set()     # tick IDs ticked in the comment before this run

    # ---------------------------------------------------------------- the comment

    def changed(self):
        return [it for k, it in self.h.items.items() if self.status[k] in ("new", "modified")]

    def render(self):
        """The map's part of the comment: its own problems (if any), the summary, Files, Changes."""
        files, changes = self.folder_tree(), self.tree() + self.other_lines()
        summary = self.check_shown()
        self.check_links()
        out = []
        if self.errors:
            out.append(f"### ❌ {len(self.errors)} problem(s) in the map: the check fails")
            for p, line, rule, msg in self.errors:
                out.append(f"- **{rule}** · {self._loc(p, line)} · {msg}")
            out.append("")
        out += [summary]
        out += ["", "### Files", ""] + files
        out += ["", "### Changes", ""] + changes
        return "\n".join(out) + "\n"

    # ---------------------------------------------------------------- every change is shown

    def _changed_lines(self, side):
        """{(path, line): text} of every changed .gd line on one side ("-" base, "+" head), blank
        ones left out."""
        return {(p, n): t for p, d in self.diff.items() for n, t in d[side].items() if t.strip()}

    def diff_rows(self, old, new):
        """Every line of one thing as (text, place) rows, for drawn(). place lists where the line is
        in git's diff: ("-", file, old line) and/or ("+", file, new line); None for a line that's
        only context.
          old only (removed):  every line "- ", each its old line
          new only (new):      every line "+ ", each its new line
          old and new:         modified: "- " / "+ " exactly where git's diff has the line"""
        a = old.full.split("\n") if old else []
        b = new.full.split("\n") if new else []
        gone = self.diff.get(old.path, {}).get("-", {}) if old else {}
        added = self.diff.get(new.path, {}).get("+", {}) if new else {}
        out, i, j = [], 0, 0
        while i < len(a) or j < len(b):
            if i < len(a) and (new is None or old.first + i in gone):          # a removed line
                out.append((f"- {a[i]}", [("-", old.path, old.first + i)]))
                i += 1
            elif j < len(b) and (old is None or new.first + j in added):        # an added line
                out.append((f"+ {b[j]}", [("+", new.path, new.first + j)]))
                j += 1
            elif i < len(a) and j < len(b) and a[i] == b[j]:                    # the same in both
                out.append((f"  {b[j]}", None))
                i, j = i + 1, j + 1
            else:            # git pairs these with lines outside this thing: show both sides as changed
                if i < len(a):
                    out.append((f"- {a[i]}", None))
                    i += 1
                if j < len(b):
                    out.append((f"+ {b[j]}", None))
                    j += 1
        return out

    def drawn(self, rows):
        """Draws rows: returns their text, one line each, for the comment. Each changed line (a row
        with a place) is written down for check_shown, and above each code block goes a hidden
        marker, [side, file, first line, first row, count], naming the block's rows that show
        git's changed lines (blank ones left out), for verify_map.py."""
        out, in_diff = [], True        # rows from diff_rows are diff lines: "+ text" / "- text"
        for i, (text, place) in enumerate(rows):
            for side, p, n in place or []:
                self.shown[side][(p, n)] = text[2:] if in_diff else text
            if text.startswith("```"):
                in_diff = text in ("```diff", "```")
            if text.startswith("```") and text != "```":                        # a block opens
                end = next(k for k in range(i + 1, len(rows)) if rows[k][0] == "```")
                marks = []
                for row, (_, places) in enumerate(rows[i + 1:end]):
                    for side, p, n in places or []:
                        if not self.diff.get(p, {}).get(side, {}).get(n, "").strip():
                            continue
                        last = next((m for m in reversed(marks) if m[0] == side and m[1] == p), None)
                        if last and last[2] + last[4] == n and last[3] + last[4] == row:
                            last[4] += 1
                        else:
                            marks.append([side, p, n, row, 1])
                if marks:
                    out.append(f"<!-- map-check {json.dumps(marks)} -->")
            out.append(text)
        return out

    # ---------------------------------------------------------------- ticks that last

    def tick_id(self, it, removed):
        """Same code, same ID: a tick carries over to the next push, and every copy of an entry
        shares it. A change to the code (or, for a modified one, to its old code) makes a new ID."""
        old = self.old.get(it.key) if not removed and self.status.get(it.key) == "modified" else None
        return tick_hash("removed" if removed else "shown", it.path, it.kind, it.name, it.words(),
                         old.words() if old is not None else "")

    def box(self, tick):
        return f"- [{'x' if tick in self.ticked else ' '}] <!-- tick:{tick} --> "

    def other_lines(self):
        """Changed lines outside every function and member (extends, class_name, comments, enum
        braces): one entry per file, on its own."""
        inside = {"-": set(), "+": set()}
        for side, proj in (("-", self.b), ("+", self.h)):
            for it in list(proj.items.values()) + proj.twice:
                inside[side].update((it.path, n) for n in it.span())
        out = []
        for p in sorted(self.diff):
            rows = [(s, n, self.diff[p][s][n]) for s in "-+" for n in sorted(self.diff[p][s])
                    if self.diff[p][s][n].strip() and (p, n) not in inside[s]]
            if not rows:
                continue
            tick = tick_hash("other", p, *[f"{s}{t}" for s, _, t in rows])
            out += ["---", "", f"{self.box(tick)}<details><summary><b><code>{p}</code></b> lines outside functions and "
                    f"members</summary>", ""]
            for s, group in self.line_groups(rows):
                first, last = group[0][0], group[-1][0]
                where = f"line {first}" if first == last else f"lines {first}–{last}"
                block = [("```diff", None)] + [(f"{s} {t}", [(s, p, n)]) for n, t in group] + [("```", None)]
                out += ["  " + self.anchor(s, p, first, ("was " if s == "-" else "") + where, group[0][1], last), "",
                        *["  " + l for l in self.drawn(block)], ""]
            out += ["  </details>", ""]
        return out

    def check_links(self):
        """Every file link points at the line it names: that line, read from git, has the text the
        map shows there. Fails as "wrong link" otherwise."""
        files = {}
        for side, path, line, want in sorted(set(self.links)):
            rev = self.revs.get(side)
            if rev is None:
                continue
            if (rev, path) not in files:
                files[(rev, path)] = git("show", f"{rev}:{path}").replace("\r", "").split("\n")
            lines = files[(rev, path)]
            have = lines[line - 1] if 0 < line <= len(lines) else ""
            if have != want:
                which = "the version before the PR" if side == "-" else "the PR's version"
                self.err(path, line, "wrong link", f"a link into {which} at line {line} finds `{have.strip()}`, "
                         f"not `{want.strip()}`")

    @staticmethod
    def line_groups(rows):
        """(side, [(line, text), ...]) for each run of neighbouring lines on one side."""
        groups = []
        for s, n, t in rows:
            if groups and groups[-1][0] == s and groups[-1][1][-1][0] == n - 1:
                groups[-1][1].append((n, t))
            else:
                groups.append((s, [(n, t)]))
        return groups

    def check_shown(self):
        """Every changed .gd line in git's diff is in an entry the map shows, and every changed
        file is in Files. Fails otherwise, so nothing changed can be left out of the map."""
        total = 0
        for side, word in (("-", "removed"), ("+", "added")):
            want = self._changed_lines(side)
            total += len(want)
            for (p, n), text in sorted(want.items()):
                shown = self.shown[side].get((p, n))
                if shown is None:
                    self.err(p, n, "not in map", f"this {word} line isn't shown in the review map")
                elif shown.rstrip() != text.rstrip():      # trailing spaces don't show on the page
                    self.err(p, n, "not as in git", f"the map shows this {word} line as `{shown.strip()}`; "
                             f"git's diff has `{text.strip()}`")
        for _, p in self.touched:
            if p not in self.files_shown:
                self.err(p, 1, "not in map", "this changed file isn't listed under Files")
        return (f"Every change is in this map: {total} changed line(s) in {len(self.diff)} script(s) "
                f"(git diff, blank lines left out) and {len(self.touched)} changed file(s).")

    def changed_in_file(self, p):
        """File p's new, modified and removed functions and variables, as two closed toggles (code
        that only moved is left out). Each: the same checkbox as its entry in Changes, its name, its
        tag and a link (a removed one into the version before the PR)."""
        order = {"new": 0, "modified": 1, "removed": 2}
        things = [(it, False, self.status[it.key]) for it in self.h.items.values()
                  if it.path == p and self.status.get(it.key) in ("new", "modified")]
        things += [(g, True, "removed") for g in self.removed if g.path == p]
        things.sort(key=lambda x: (order[x[2]], x[0].line))
        out = []
        for title, group in (("Functions", [x for x in things if x[0].kind not in VALUE_KINDS]),
                             ("Variables", [x for x in things if x[0].kind in VALUE_KINDS])):
            if not group:
                continue
            rows = []
            for it, removed, tag in group:
                first = it.text.split(chr(10))[0]
                place = (self.anchor("-", it.path, it.line, f"was {it.path}:{it.line}", first) if removed
                         else self.anchor("+", it.path, it.line, f"{it.path}:{it.line}", first))
                old = None if removed else self.old.get(it.key)
                moved = f" · moved from <code>{html.escape(old.path)}</code>" if old is not None and old.path != it.path else ""
                rows.append(f"{self.box(self.tick_id(it, removed))}<code>{html.escape(it.name)}</code> {tag} · {place}{moved}")
            out.append(f"<details><summary>{title} ({len(group)})</summary>\n\n" + "\n".join(rows)
                       + "\n\n</details>")
        return out

    def moved_marker(self, g, it):
        """A hidden marker for code moved unchanged: [old file, new file, [[old line, new line], ...]],
        blank lines left out. Its lines aren't drawn; verify_map.py checks each pair is in git's
        diff with the same text on both sides."""
        a, b = g.full.split("\n"), it.full.split("\n")
        olds = [(g.first + i, l) for i, l in enumerate(a) if l.strip()]
        news = [(it.first + j, l) for j, l in enumerate(b) if l.strip()]
        for (o, lo), (n, ln) in zip(olds, news):
            self.shown["-"][(g.path, o)] = lo
            self.shown["+"][(it.path, n)] = ln
        return f"<!-- map-moved {json.dumps([g.path, it.path, [[o, n] for (o, _), (n, _) in zip(olds, news)]])} -->"

    def anchor(self, side, path, line, label, want, last=None):
        """A link to `path` at `line`: in the PR's version ("+") or the version before it ("-").
        `want` is the text that line must have; check_links compares it with git. `last`: the
        link highlights line to last."""
        base = self.link if side == "+" else self.link_base
        if not base:
            return label
        self.links.append((side, path, line, want))
        span = f"#L{line}-L{last}" if last and last != line else f"#L{line}"
        return f'<a href="{base}/{path}{span}">{label}</a>'

    def folder_tree(self):
        """Files with new / modified / removed. Under a file, its new, modified and removed functions
        and variables, each a closed toggle with a count; each name has the same checkbox as its
        entry in Changes. Under a file code moved out of unchanged, one line,
        "Moved to <file>", with a hidden marker pairing each moved line with where it is now."""
        tags = {"A": "new", "M": "modified", "D": "removed"}
        touched = sorted(p for _, p in self.touched)
        tag_of = {p: tags.get(st[0], "modified") for st, p in self.touched}
        out = ["<ul>"]
        for d in sorted({os.path.dirname(p) for p in touched}):
            out.append(f"<li><b>{html.escape(d or '.')}/</b><ul>")
            for p in [q for q in touched if os.path.dirname(q) == d]:
                out.append(f"<li><!-- map-file {p} --><code>{html.escape(os.path.basename(p))}</code> {tag_of[p]}")
                self.files_shown.add(p)
                out += self.changed_in_file(p)
                dests = {}
                for g, it, same in self.moved_out:
                    if g.path == p and same:          # moved and changed ones are in Changes
                        dests.setdefault(it.path, []).append((g, it))
                for dest, pairs in sorted(dests.items()):
                    marks = "".join(self.moved_marker(g, it) for g, it in sorted(pairs, key=lambda x: x[0].line))
                    out.append(f"<br>Moved to <code>{html.escape(dest)}</code>{marks}")
                out.append("</li>")
            out.append("</ul></li>")
        out.append("</ul>")
        return out

    def tree(self):
        """Each changed thing nothing changed uses, on its own; what it uses stacked under it."""
        changed = self.changed()
        # a second declaration of a name in one file: shown on its own, added or removed
        again_new = [it for it in self.h.twice if not any(g.key == it.key and g.words() == it.words() for g in self.b.twice)]
        again_gone = [g for g in self.b.twice if not any(it.key == g.key and it.words() == g.words() for it in self.h.twice)]
        self.again = {id(it) for it in again_new}
        if not changed and not self.removed and not again_new and not again_gone:
            return ["Nothing changed in the scripts."]
        ch_keys = {it.key for it in changed}
        self.removed_parent = {g.key: self._removed_parents(g) for g in self.removed}
        tops = [(it, False) for it in sorted(changed, key=lambda x: (x.kind != "func", x.path, x.line))
                if not any(u.key in ch_keys and u.key != it.key for u in self.h.callers[it.key])]
        tops += [(g, True) for g in self.removed if not self.removed_parent[g.key]]
        tops += [(it, False) for it in again_new] + [(g, True) for g in again_gone]
        out = []
        for n, (it, removed) in enumerate(tops):
            if n:
                out += ["---", ""]          # a line between entries that stand on their own
            out += self.entry(it, removed, (it.key,), 0)
        return out

    def entry(self, it, removed, stack, depth):
        """A checkbox and a toggle: its code, then Variables and Functions it uses, each a toggle."""
        pad = "  " * depth
        out = [f"{pad}{self.box(self.tick_id(it, removed))}<details><summary>{self.head_line(it, removed)}</summary>", ""]
        also = self.also_used_by(it, removed)
        if also:
            out += [f"{pad}  Also used by: " + " · ".join(also), ""]
        out += [f"{pad}  {l}" if l else "" for l in self.drawn(self.code(it, removed))]
        kids = [(k, kr) for k, kr in self.uses(it, removed)
                if it.kind == "func" and k.key not in stack and (kr or self.is_changed(k))]  # only under functions
        if kids:
            out += [f"{pad}  <blockquote>", ""]
            for title, group in (("Variables", [k for k in kids if k[0].kind in VALUE_KINDS]),
                                 ("Functions", [k for k in kids if k[0].kind not in VALUE_KINDS])):
                if not group:
                    continue
                out += [f"{pad}  <details><summary><b>{title} ({len(group)})</b></summary>", ""]
                for kid, kid_removed in group:
                    out += self.entry(kid, kid_removed, stack + (kid.key,), depth + 1)
                out += [f"{pad}  </details>", ""]
            out += ["", f"{pad}  </blockquote>", ""]
        return out + [f"{pad}  </details>", ""]

    def also_used_by(self, it, removed):
        """What uses it besides functions naming it: variables, constants, inner classes, a string
        naming it, a scene. Listed in its entry, each linked to its line; the map nests under none."""
        proj, side = (self.b, "-") if removed else (self.h, "+")
        seen, out = set(), []

        def add(label, path, n, text):
            if (label, path, n) not in seen:
                seen.add((label, path, n))
                out.append(f"{label} ({self.anchor(side, path, n, f'{path}:{n}', text)})")

        def line_of(user, text):          # the file line of `text` inside `user`
            rows = user.text.split("\n")
            return user.line + rows.index(text) if text in rows else user.line

        for u, text in proj.users.get(it.key, []):
            if u.kind != "func":
                add(f"{'inner class' if u.kind == 'class' else u.kind} <code>{u.name}</code>", u.path, line_of(u, text), text)
        for u, text in proj.in_strings.get(it.key, []):
            if u.kind == "func":
                add(f'"{it.name}" in a string in <code>{u.name}</code>', u.path, line_of(u, text), text)
        for p, n in proj.data_refs.get(it.name, []):
            add(f"<code>{p}</code>", p, n, proj.files[p].split("\n")[n - 1])
        return out

    def head_line(self, it, removed):
        """Name, new / modified / removed (nothing = unchanged), place, and "moved from" if it moved."""
        first = it.text.split("\n")[0]       # the line the link points at
        if removed:
            return f"<b><code>{it.name}</code></b> removed · was " + \
                self.anchor("-", it.path, it.line, f"{it.path}:{it.line}", first)
        tag = {"new": " new", "modified": " modified"}.get(self.status.get(it.key), "")
        if id(it) in self.again:
            tag = " new · declared again"
        old = self.old.get(it.key)
        moved = f" · moved from <code>{old.path}</code>" if old is not None and old.path != it.path else ""
        place = self.anchor("+", it.path, it.line, f"{it.path}:{it.line}", first)
        return f"<b><code>{it.name}</code></b>{tag} · {place}{moved}"

    def code(self, it, removed):
        """(text, place) rows: the whole function, changed lines marked + / - where git's diff has
        them. A modified function also gets its clean code now, in a closed toggle."""
        full = it.full.split("\n")         # with its ## lines
        plain = lambda lines: [(l, None) for l in lines]
        if removed:
            return plain(["```diff"]) + self.diff_rows(it, None) + plain(["```", ""])
        status = self.status.get(it.key)
        if status == "new" or id(it) in self.again:
            return plain(["```diff"]) + self.diff_rows(None, it) + plain(["```", ""])
        if status != "modified":
            return plain(["```gdscript", *full, "```", ""])
        old = self.old[it.key]
        out = plain(["```diff"]) + self.diff_rows(old, it) + plain(["```", ""])
        for g, moved_to, same in self.moved_out:      # other copies that moved into it, changed
            if moved_to is it and g is not old and not same:
                out += plain([f"Also moved here from <code>{g.path}</code>:", "", "```diff"])
                out += self.diff_rows(g, None) + plain(["```", ""])
        if it.kind == "func":
            out += plain(["<details><summary>Code now</summary>", "", "```gdscript", *it.text.split("\n"), "```", "",
                          "</details>", ""])
        return out

    def uses(self, it, removed):
        """Every function, inner class, variable, constant and signal of the project it uses;
        for a modified one, the removed ones it used to call too."""
        proj = self.b if removed else self.h
        found = []
        for name, dotted, _l in it.refs:
            if dotted == "string":                # a name in a string doesn't nest anything
                continue
            for t in proj.resolve(name, dotted, it):
                if t is it or any(t is f for f, _ in found):
                    continue
                if not removed:
                    found.append((t, False))
                elif t in self.removed:
                    found.append((t, True))
        if not removed and self.status.get(it.key) == "modified":
            for g in self.removed:
                if it in self.removed_parent.get(g.key, []) and not any(g is f for f, _ in found):
                    found.append((g, True))
        return found

    def is_changed(self, it):
        return self.status.get(it.key) in ("new", "modified")

    def _removed_parents(self, g):
        """The functions that named a removed item before: changed ones (as they are now) or removed ones."""
        ps = []
        for u in self.b.callers.get(g.key, []):
            hk = next((k for k, o in self.old.items() if o is u), None)
            if hk and self.status.get(hk) == "modified":
                ps.append(self.h.items[hk])
            elif u in self.removed and u is not g:
                ps.append(u)
        return ps



TICK = re.compile(r"^\s*- \[([ xX])\] <!-- tick:(\w+) -->", re.M)


def tick_hash(*parts):
    return hashlib.sha1("\x00".join(parts).encode("utf-8")).hexdigest()[:12]


def ticked_ids(comment):
    """Tick IDs ticked in a review-map comment."""
    return {m.group(2) for m in TICK.finditer(comment or "") if m.group(1) != " "}


def git_diff_lines(base, head):
    """{path: {"-": {base line: text}, "+": {head line: text}}} for every .gd file, from git's own
    diff: what the map must show."""
    out, path, old_n, new_n = {}, None, 0, 0
    for l in git("diff", "-U0", "--no-renames", "--no-color", base, head, "--", "*.gd").split("\n"):
        if l.startswith("diff --git"):
            path = None
        elif l.startswith("--- ") or l.startswith("+++ "):
            if l.startswith("+++ ") and l != "+++ /dev/null":
                path = l[6:]
            elif l.startswith("--- ") and l != "--- /dev/null":
                path = l[6:]
            if path:
                out.setdefault(path, {"-": {}, "+": {}})
        elif l.startswith("@@"):
            m = re.match(r"@@ -(\d+)(?:,\d+)? \+(\d+)(?:,\d+)? @@", l)
            old_n, new_n = int(m.group(1)), int(m.group(2))
        elif l.startswith("-") and path:
            out[path]["-"][old_n] = l[1:]
            old_n += 1
        elif l.startswith("+") and path:
            out[path]["+"][new_n] = l[1:]
            new_n += 1
    return out


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("base")
    ap.add_argument("head")
    ap.add_argument("--out", required=True, help="where to write the map part of the comment (outside the repo)")
    ap.add_argument("--link", help="file link base, e.g. https://github.com/OWNER/REPO/blob/SHA")
    ap.add_argument("--ticked", help="the review-map comment before this run: its ticks carry over")
    a = ap.parse_args()
    base_rev = git("merge-base", a.base, a.head).strip()
    touched = [tuple(l.split("\t", 1)) for l in git("diff", "--name-status", "--no-renames", base_rev, a.head, "--").splitlines()]
    diff = git_diff_lines(base_rev, a.head)
    r = ReviewMap(Project(snapshot(base_rev)), Project(snapshot(a.head)), touched, a.link, diff)
    if a.link:
        r.link_base = a.link.rsplit("/", 1)[0] + "/" + base_rev     # .../blob/<the commit before the PR>
        r.revs = {"-": base_rev, "+": a.head}
    if a.ticked and os.path.exists(a.ticked):
        with open(a.ticked, encoding="utf-8") as f:
            r.ticked = ticked_ids(f.read())
    text = r.render()
    with open(a.out, "w", encoding="utf-8") as f:
        f.write(text)
    if os.environ.get("GITHUB_ACTIONS"):
        for p, line, rule, msg in r.errors:
            print(f"::error file={p},line={line},title={rule}::{msg}")
    print(f"{len(r.errors)} problem(s)")
    return 1 if r.errors else 0


if __name__ == "__main__":
    sys.exit(main())
