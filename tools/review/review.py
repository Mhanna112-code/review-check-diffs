"""Review check for a Godot project's pull request.

Reads two commits (the PR's base and head) with git and never writes to the
repo. Prints the rules' part of the comment (--out) and exits 1 when a rule fails.

Fails:
  unused         a function or member (var / const / signal / enum / inner class) nothing uses;
                 an enum element nothing reads (unless the enum is listed whole: keys(), values())
  still used     a removed name is still used (code, tests, scenes, docs, comments)
  same name      a name declared twice in one file; one function, inner class or enum name in
                 two scripts that don't extend each other; one member variable name in two such
                 scripts (when the PR adds a copy; same for a signal); one constant name in two files (an alias
                 NAME := Import.NAME is fine; elements of `enum {...}` count as constants); one
                 import name loading different files; one file preloaded under different names
  same name      anything (function, member, enum, inner class, local, parameter) named like a
                 class_name; a member variable (a preload too), constant, signal or enum named
                 like a function in another file (in the same file: declared twice)
  shadows        a lambda parameter named like a local above it in the same function; a local
                 in an inner class's function named like the script's member var or constant
  same file name two scripts with the same file name in different folders
  godot name     a function, member or inner class named like one of Godot's own
                 (built-in function, constant or class: godot_names.txt); a local or
                 parameter named like a built-in constant (PI, KEY_A), which Godot lets through
  missing file   a res:// path to a file that isn't there
  wrong import   NAME := Import.X where Import's file has no X (Godot's parse check stops every
                 other wrong import: prove_wrong_imports.py)

The review map (what changed, where) is review_map.py; it imports this file.
"""
import argparse
import difflib
import os
import re
import subprocess
import sys

# Functions Godot calls itself: they need no caller in the code.
GODOT_CALLBACKS = {
    "_init", "_static_init", "_ready", "_process", "_physics_process", "_input", "_unhandled_input",
    "_unhandled_key_input", "_shortcut_input", "_enter_tree", "_exit_tree", "_notification", "_draw",
    "_gui_input", "_get_configuration_warnings", "_get", "_set", "_get_property_list",
    "_property_can_revert", "_property_get_revert", "_validate_property", "_to_string",
    "_integrate_forces", "_can_drop_data", "_drop_data", "_get_drag_data", "_has_point",
    "_make_custom_tooltip", "_get_minimum_size", "_run", "_initialize", "_finalize",
}


def _godot_names():
    """{name: function | constant | class} that Godot already owns (godot_names.txt)."""
    path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "godot_names.txt")
    with open(path, encoding="utf-8") as f:
        return {l.split()[1]: l.split()[0] for l in f if l.strip() and not l.startswith("#")}


GODOT_NAMES = _godot_names()
VALUE_KINDS = ("var", "const", "signal", "enum")     # shown under "Variables"; the rest under "Functions"
NAMED_KINDS = ("func", "class", "enum")     # one name in two unrelated scripts fails
KIND_WORDS = {"func": "function", "var": "variable", "const": "constant", "signal": "signal",
              "enum": "enum", "class": "inner class"}
CODE_FILES = (".gd",)
DATA_FILES = (".tscn", ".tres", ".cfg", ".godot")
DOC_FILES = (".md",)
IDENT = re.compile(r"[A-Za-z_]\w*")


# ------------------------------------------------------------------ git (read only)

def git(*args):
    return subprocess.run(["git", *args], capture_output=True, text=True, encoding="utf-8",
                          check=True).stdout


def snapshot(rev):
    """{path: text} of the files at a commit that the check reads."""
    names = git("ls-tree", "-r", "--name-only", rev).splitlines()
    out = {}
    for n in names:
        if n.endswith(CODE_FILES + DATA_FILES + DOC_FILES) or n == "project.godot":
            out[n] = git("show", f"{rev}:{n}").replace("\r\n", "\n")
    out["__all__"] = names
    return out


# ------------------------------------------------------------------ reading GDScript

def split_line(line):
    """(code with strings blanked, [string contents], comment)."""
    code, strings, i, n = [], [], 0, len(line)
    while i < n:
        c = line[i]
        if c == "#":
            return "".join(code), strings, line[i + 1:]
        if c in "\"'":
            j = i + 1
            while j < n and line[j] != c:
                j += 2 if line[j] == "\\" else 1
            strings.append(line[i + 1:j])
            code.append(c + " " * max(0, j - i - 1) + c)
            i = j + 1
            continue
        code.append(c)
        i += 1
    return "".join(code), strings, ""


class Item:
    """One function or member of a script, at one commit."""

    def __init__(self, kind, name, path, line, text, doc):
        self.kind, self.name, self.path, self.line = kind, name, path, line
        self.text = text          # the whole definition (a function's lines, a member's line)
        self.doc = doc            # its ## lines and end-of-line comment
        self.refs = []            # (name, dotted, line text) of every name it uses
        self.value = ""           # a member's value (text after = / :=)
        self.first = line         # its first line: the top ## line above it, if any
        self.full = text          # its ## lines and its definition, as in the file

    @property
    def key(self):
        return (self.path, self.name)

    @property
    def last(self):
        return self.line + self.text.count("\n")

    def span(self):
        return range(self.first, self.last + 1)

    def words(self):
        """Its ## lines and definition without blank lines: equal words mean unchanged."""
        return "\n".join(l.rstrip() for l in self.full.split("\n") if l.strip())

    def body(self):
        """Its code without comments or blank lines: equal bodies mean unchanged."""
        out = []
        for l in self.text.split("\n"):
            code = split_line(l)[0].rstrip()
            if code.strip():
                out.append(code)
        return "\n".join(out)


MEMBER = re.compile(r"^(?:@\w+(?:\([^)]*\))?\s+)*(?:static\s+)?(var|const|signal)\s+(\w+)")
FUNC = re.compile(r"^(?:static\s+)?func\s+(\w+)\s*\(([^)]*)\)")
INNER_CLASS = re.compile(r"^class\s+(\w+)()")
ENUM = re.compile(r"^enum\s*(\w*)\s*\{")
PRELOAD = re.compile(r'preload\(\s*"res://([^"]+)"\s*\)')


LAMBDA = re.compile(r"\bfunc\s*\w*\s*\(([^)]*)\)")
LOCAL = re.compile(r"\b(?:var|const)\s+(\w+)|\bfor\s+(\w+)\s+in\b")


def _param_names(params):
    return [m.group(0) for m in (IDENT.match(p.strip()) for p in params.split(",")) if m]


def _local_names(code):
    return [m.group(1) or m.group(2) for m in LOCAL.finditer(code)]


def _locals_by_line(it):
    """(name, line, "local" | "parameter") for every local, loop variable and parameter (lambdas'
    too) inside a function or inner class."""
    for n, l in enumerate(it.text.split("\n"), it.line):
        code = split_line(l)[0]
        for name in _local_names(code):
            yield name, n, "local"
        for lam in LAMBDA.finditer(code):
            for name in _param_names(lam.group(1)):
                yield name, n, "parameter"


def _enum_items(path, lines, i, doc):
    """(items, next line) for the enum starting at line i. `enum State {...}` is one item that
    keeps its elements; each element of `enum {...}` is a class constant, so it is a const item."""
    e = i
    while "}" not in split_line(lines[e])[0] and e + 1 < len(lines):
        e += 1
    elements = []                          # (name, line)
    for k in range(i, e + 1):
        code = split_line(lines[k])[0]
        if k == i:
            code = code[code.index("{") + 1:]
        for part in code.split("}")[0].split(","):
            element = IDENT.match(part.strip())
            if element:
                elements.append((element.group(0), k + 1))
    name = ENUM.match(lines[i]).group(1)
    if name:
        it = Item("enum", name, path, i + 1, "\n".join(lines[i:e + 1]), doc)
        it.elements = elements
        return [it], e + 1
    return [Item("const", n, path, line, lines[line - 1], doc) for n, line in elements], e + 1


def parse_gd(path, text):
    """Items, extends path, imports {Name: res path}, locals (names declared inside functions)."""
    lines = text.split("\n")
    items, imports, local_names, extends = [], {}, set(), None
    i = 0
    while i < len(lines):
        l = lines[i]
        doc = []
        k = i - 1
        while k >= 0 and lines[k].startswith("##"):
            doc.insert(0, lines[k][2:].strip())
            k -= 1
        m = re.match(r'^extends\s+"(res://[^"]+)"', l)
        if m:
            extends = m.group(1)[6:]
        if ENUM.match(l):
            its, i = _enum_items(path, lines, i, doc)
            items += its
            continue
        m = MEMBER.match(l)
        if m:
            code, strings, comment = split_line(l)
            it = Item(m.group(1), m.group(2), path, i + 1, l, doc + ([comment.strip()] if comment.strip() else []))
            vm = re.search(r":?=(?!=)", code[m.end():])
            it.value = l[m.end() + vm.end():len(code)].strip() if vm else ""
            it.refs = _refs(code[m.end():], strings, l)
            pm = PRELOAD.search(l)
            if pm and m.group(1) == "const":
                imports[m.group(2)] = pm.group(1)
            items.append(it)
            i += 1
            continue
        m = FUNC.match(l) or INNER_CLASS.match(l)       # a block: its indented lines belong to it
        if m:
            kind = "class" if l.startswith("class") else "func"
            e = i + 1
            while e < len(lines) and (lines[e] == "" or lines[e][0] in "\t " or lines[e].startswith("#") and not lines[e].startswith("##")):
                e += 1
            while lines[e - 1].strip() == "" or (lines[e - 1].startswith("#") and e - 1 > i):
                e -= 1
            it = Item(kind, m.group(1), path, i + 1, "\n".join(lines[i:e]), doc)
            local_names.update(_param_names(m.group(2)))
            refs = []
            for n_, bl in enumerate(lines[i:e]):
                code, strings, _ = split_line(bl)
                if n_ == 0:
                    code = code[m.end(1):]
                refs += _refs(code, strings, bl)
                local_names.update(_local_names(code))
            if kind == "class":       # a name an inner class declares itself is its own, not the script's
                own = set(re.findall(r"(?m)^\s+(?:var|const)\s+(\w+)", it.text))
                refs = [r for r in refs if r[1] or r[0] not in own]
            it.refs = refs
            items.append(it)
            i = e
            continue
        i += 1
    for it in items:
        while it.first > 1 and lines[it.first - 2].startswith("##"):
            it.first -= 1
        it.full = "\n".join(lines[it.first - 1:it.last])
    return items, extends, imports, local_names


def _refs(code, strings, line):
    out = []
    for m in IDENT.finditer(code):
        dotted = m.start() > 0 and code[m.start() - 1] == "."
        out.append((m.group(0), dotted, line))
    for s in strings:                      # call("name"), &"name", connect("name") ...
        if IDENT.fullmatch(s):
            out.append((s, "string", line))  # counts as used; never nests it in the map
    return out


class Project:
    """Every script's items at one commit, plus who uses what."""

    def __init__(self, files):
        self.files = files
        self.all_paths = set(files["__all__"])
        self.items, self.extends, self.imports, self.locals = {}, {}, {}, set()
        self.twice = []                   # a name declared again in the same file
        self.class_names = {}             # class_name -> its file
        for p, t in files.items():
            if p.endswith(".gd"):
                cn = re.search(r"^class_name\s+(\w+)", t, re.M)
                if cn:
                    self.class_names[cn.group(1)] = p
                its, ext, imp, loc = parse_gd(p, t)
                self.extends[p], self.imports[p] = ext, imp
                self.locals |= loc
                for it in its:
                    if it.key in self.items:
                        self.twice.append(it)
                    else:
                        self.items[it.key] = it
        self.by_name = {}
        for it in self.items.values():
            self.by_name.setdefault(it.name, []).append(it)
        self.data_refs = self._data_refs()
        self.users = {k: [] for k in self.items}      # item key -> [(user item, line text)]
        self.callers = {k: [] for k in self.items}    # item key -> functions whose code names it (the map nests by these)
        self.in_strings = {k: [] for k in self.items}  # item key -> [(user item, line text)] naming it in a string
        for it in self.items.values():
            for name, dotted, line in it.refs:
                for target in self.resolve(name, dotted, it):
                    if target is not it:
                        self.users[target.key].append((it, line))
                        if dotted == "string":
                            self.in_strings[target.key].append((it, line))
                        if it.kind == "func" and dotted != "string" and it not in self.callers[target.key]:
                            self.callers[target.key].append(it)

    def chain(self, path):
        """The script, the scripts it extends, and the ones that extend it."""
        up, p = [], path
        while p and p not in up:
            up.append(p)
            p = self.extends.get(p)
        down = [q for q in self.extends if path in self.ancestors(q)]
        return up + down

    def ancestors(self, path):
        out, p = [], self.extends.get(path)
        while p and p not in out:
            out.append(p)
            p = self.extends.get(p)
        return out

    def resolve(self, name, dotted, user):
        cands = self.by_name.get(name, [])
        if not cands:
            return []
        if name == "super":
            return []
        if not dotted:
            near = [c for c in cands if c.path in self.chain(user.path)]
            if near:
                return near
            return []                     # a local or a built-in with the same name
        return cands

    def _data_refs(self):
        """Names used by scenes and resources: signal connections, saved properties."""
        out = {}
        for p, t in self.files.items():
            if not p.endswith((".tscn", ".tres")):
                continue
            for n, l in enumerate(t.split("\n"), 1):
                for m in re.finditer(r'method="(\w+)"', l):
                    out.setdefault(m.group(1), []).append((p, n))
                m = re.match(r"^(\w+)\s*=", l)
                if m:
                    out.setdefault(m.group(1), []).append((p, n))
        return out

    def is_used(self, it):
        if it.kind == "func" and it.name in GODOT_CALLBACKS:
            return True
        if it.name in self.data_refs:
            return True
        group = [it] + [c for c in self.by_name[it.name] if c is not it and c.path in self.chain(it.path)]
        return any(u is not g for g in group for u, _ in self.users[g.key])

    def defined(self, name):
        return name in self.by_name or name in self.locals


# ------------------------------------------------------------------ comparing the two commits

class Review:
    def __init__(self, base, head, touched, link=None):
        self.b, self.h, self.link = base, head, link
        self.touched = touched  # [(A|M|D, path)] from git diff --name-status
        self.errors = []
        self.status = {}        # head key -> "new" | "modified" | "unchanged"
        self.old = {}           # head key -> base Item it is compared with
        self.moved_out = []     # (base Item, head Item, unchanged?)
        self.removed = []       # base Items gone (not moved)
        self._match()

    def where(self, it, line=None):
        line = line or it.line
        if self.link:
            return f"[{it.path}:{line}]({self.link}/{it.path}#L{line})"
        return f"{it.path}:{line}"

    def _match(self):
        b, h = self.b, self.h
        gone = {k: it for k, it in b.items.items() if k not in h.items}
        taken = set()
        for k, it in sorted(h.items.items()):
            if k in b.items:
                self.old[k] = b.items[k]
                self.status[k] = "unchanged" if b.items[k].words() == it.words() else "modified"
                continue
            srcs = [g for g in gone.values() if g.name == it.name and g.kind == it.kind]
            if not srcs:
                self.status[k] = "new"
                continue
            same = [g for g in srcs if g.words() == it.words()]
            if same:
                self.status[k] = "unchanged"
                self.old[k] = same[0]
                for g in same:
                    self.moved_out.append((g, it, True))
                    taken.add(g.key)
            else:
                best = max(srcs, key=lambda g: difflib.SequenceMatcher(None, g.body(), it.body()).ratio())
                self.status[k] = "modified"
                self.old[k] = best
                for g in srcs:                  # every copy that matched the old one moved too
                    if g.body() == best.body():
                        self.moved_out.append((g, it, False))
                        taken.add(g.key)
        self.removed = [g for k, g in sorted(gone.items()) if k not in taken]

    # ---------------------------------------------------------------- rules

    def check(self):
        h = self.h
        for it in sorted(h.items.values(), key=lambda x: (x.path, x.line)):
            if not h.is_used(it):
                what = "function" if it.kind == "func" else it.kind
                self.err(it.path, it.line, "unused", f"`{it.name}` ({what}) is not used anywhere")
            elif it.kind == "enum":
                self._unused_enum_elements(it)
        for g in self.removed:
            if h.defined(g.name) or g.name in GODOT_CALLBACKS:   # Godot's own names stay Godot's
                continue
            for p, line, how in self._mentions(g.name):
                self.err(p, line, "still used", f"`{g.name}` was removed but is still {how}")
        for it in sorted(h.items.values(), key=lambda x: (x.path, x.line)):
            if it.name in GODOT_NAMES:
                self.err(it.path, it.line, "godot name",
                         f"`{it.name}` is already Godot's built-in {GODOT_NAMES[it.name]} `{it.name}`")
            if it.kind in ("func", "class"):
                self._local_godot_constants(it)
        names = {}                         # functions, inner classes and enums
        for it in h.items.values():
            if it.kind in NAMED_KINDS and it.name not in GODOT_CALLBACKS:
                names.setdefault(it.name, []).append(it)
        for name, its in sorted(names.items()):
            for a in its:
                clash = [o for o in its if o is not a and not self._related(a, o, name)
                         and {a.kind, o.kind} != {"func", "enum"}]     # _reused_names reports those
                if clash:
                    others = ", ".join(o.path for o in clash)
                    self.err(a.path, a.line, "same name",
                             f"`{name}` is also defined in {others}, which doesn't extend this script (or the other way)")
        for p, t in h.files.items():
            if p == "__all__" or not p.endswith(CODE_FILES + DATA_FILES):
                continue
            for n, l in enumerate(t.split("\n"), 1):
                for m in re.finditer(r'res://([\w./-]+\.\w+)', l):
                    if m.group(1) not in h.all_paths:
                        self.err(p, n, "missing file", f"`res://{m.group(1)}` doesn't exist")
        for it in h.twice:
            self.err(it.path, it.line, "same name", f"`{it.name}` is declared twice in this file")
        self._shadows()
        self._reused_names()
        self._unique_variables()
        self._unique_constants()
        self._one_name_per_preload()
        self._unique_file_names()

    def _unique_variables(self):
        """A member variable or signal name lives in one script (or one family of scripts). Only
        fails when the PR adds one of the copies, so names that were already shared don't block
        every PR."""
        names = {}
        for it in self.h.items.values():
            static = re.search(r"(?<!\w)static\s+var(?!\w)", split_line(it.text)[0])
            if it.kind == "signal" or (it.kind == "var" and not static):
                names.setdefault((it.kind, it.name), []).append(it)
        for (kind, name), its in sorted(names.items()):
            what = "variable" if kind == "var" else kind
            for a in its:
                clash = [o for o in its if o is not a and not self._related(a, o, name)]
                if clash and any(self.status.get(x.key) == "new" for x in [a] + clash):
                    others = ", ".join(o.path for o in clash)
                    self.err(a.path, a.line, "same name", f"{what} `{name}` is also declared in {others}")

    def _unique_constants(self):
        """A constant (or static var) has one home. Allowed repeats: an alias to the home
        (NAME := Import.NAME) and the same preload under the same name."""
        h = self.h
        homes, preloads = {}, {}
        for it in h.items.values():
            code = split_line(it.text)[0]
            if not (it.kind == "const" or (it.kind == "var" and re.search(r"(?<!\w)static\s+var(?!\w)", code))):
                continue
            pm = re.fullmatch(r'preload\(\s*"res://([^"]+)"\s*\)', it.value)
            if pm:
                preloads.setdefault(it.name, {}).setdefault(pm.group(1), []).append(it)
            elif self._wrong_import(it):
                pass
            elif not self._alias(it):
                homes.setdefault(it.name, []).append(it)
        for name, its in sorted(homes.items()):
            if len(its) > 1:
                paths = ", ".join(sorted(i.path for i in its))
                for i in its:
                    self.err(i.path, i.line, "same name",
                             f"constant `{name}` is defined in {len(its)} files ({paths}); keep one home and "
                             f"reference it (`{name} := Import.{name}`)")
        for name, by_path in sorted(preloads.items()):
            if len(by_path) > 1:
                targets = ", ".join(sorted(by_path))
                for its in by_path.values():
                    for i in its:
                        self.err(i.path, i.line, "same name",
                                 f"import name `{name}` loads different files in different scripts ({targets})")

    def _unused_enum_elements(self, enum):
        """An element of a used named enum that nothing reads as `Name.ELEMENT`. An enum that is
        listed whole (Name.keys(), Name.values(), `in Name`) uses every element."""
        whole = re.compile(r"\b" + enum.name + r"\.(?:keys|values|size|find_key|has)\b|\bin\s+" + enum.name + r"\b")
        for p, t in self.h.files.items():
            if p.endswith(".gd") and any(whole.search(split_line(l)[0]) for l in t.split("\n")):
                return
        read = {name for it in self.h.items.values() for name, dotted, _ in it.refs if dotted}
        for name, line in enum.elements:
            if name not in read:
                self.err(enum.path, line, "unused", f"`{enum.name}.{name}` (enum element) is not used anywhere")

    def _local_godot_constants(self, it):
        """A local or parameter named like a Godot constant (PI, KEY_A). Godot itself stops locals
        named like its classes and functions, but lets these through."""
        for name, n, _ in _locals_by_line(it):
            if GODOT_NAMES.get(name) == "constant":
                self.err(it.path, n, "godot name", f"local `{name}` is already Godot's built-in constant `{name}`")

    def _reused_names(self):
        """A class_name is only that class's name: nothing else in any file (function, member,
        enum, inner class, local, parameter) may reuse it. A function's name is only that
        function's: no member variable (a preload too), constant, signal or enum in another file
        may reuse it (in the same file that is "declared twice"; locals are left to Godot)."""
        h = self.h
        funcs = {}
        for it in h.items.values():
            if it.kind == "func" and it.name not in GODOT_CALLBACKS:
                funcs.setdefault(it.name, []).append(it)
        declared = [(it.name, it.path, it.line, KIND_WORDS[it.kind]) for it in h.items.values()]
        for it in h.items.values():
            if it.kind in ("func", "class"):
                declared += [(name, it.path, n, what) for name, n, what in _locals_by_line(it)]
        for name, path, line, what in sorted(declared, key=lambda d: (d[1], d[2])):
            if name in h.class_names:
                self.err(path, line, "same name",
                         f"{what} `{name}` has the same name as the class_name in {h.class_names[name]}")
            homes = sorted({f.path for f in funcs.get(name, []) if f.path != path})
            if homes and what in ("variable", "constant", "signal", "enum"):
                self.err(path, line, "same name",
                         f"{what} `{name}` has the same name as the function `{name}` in {', '.join(homes)}")

    def _shadows(self):
        """Two shadows Godot lets through: a lambda parameter named like a local (or parameter)
        above it in the same function, and a local in an inner class's function named like
        this script's member variable or constant."""
        members = {(it.path, it.name) for it in self.h.items.values() if it.kind in ("var", "const")}
        for it in sorted(self.h.items.values(), key=lambda x: (x.path, x.line)):
            if it.kind == "func":
                self._lambda_shadows(it)
            elif it.kind == "class":
                self._inner_class_shadows(it, members)

    def _lambda_shadows(self, fn):
        lines = fn.text.split("\n")
        above = set(_param_names(FUNC.match(lines[0]).group(2)))
        for n, l in enumerate(lines[1:], fn.line + 1):
            code = split_line(l)[0]
            for lam in LAMBDA.finditer(code):
                for p in _param_names(lam.group(1)):
                    if p in above:
                        self.err(fn.path, n, "shadows",
                                 f"lambda parameter `{p}` has the same name as `{p}` above it in `{fn.name}`")
            above |= set(_local_names(code))

    def _inner_class_shadows(self, cls, members):
        lines = cls.text.split("\n")
        body = [l for l in lines[1:] if l.strip()]
        member_indent = len(body[0]) - len(body[0].lstrip()) if body else 0
        for n, l in enumerate(lines[1:], cls.line + 1):
            code = split_line(l)[0]
            indent = len(code) - len(code.lstrip())
            names = []
            if indent == member_indent and FUNC.match(code.lstrip()):
                names = _param_names(FUNC.match(code.lstrip()).group(2))
            elif indent > member_indent:
                names = _local_names(code)
            for name in names:
                if (cls.path, name) in members:
                    self.err(cls.path, n, "shadows",
                             f"`{name}` in inner class `{cls.name}` has the same name as this script's member `{name}`")

    def _one_name_per_preload(self):
        """A preloaded file goes by one name everywhere (Stats here and S there fails)."""
        names = {}                         # file -> {name: [items]}
        for it in self.h.items.values():
            pm = PRELOAD.fullmatch(it.value)
            if pm:
                names.setdefault(pm.group(1), {}).setdefault(it.name, []).append(it)
        for target, by_name in sorted(names.items()):
            if len(by_name) > 1:
                used = ", ".join(f"`{n}`" for n in sorted(by_name))
                for its in by_name.values():
                    for i in its:
                        self.err(i.path, i.line, "same name",
                                 f"`res://{target}` is preloaded under different names ({used}); use one")

    def _wrong_import(self, it):
        """NAME := Import.OTHER where Import's file has no OTHER: say so plainly."""
        m = re.fullmatch(r"([A-Za-z_]\w*)\.(\w+)", it.value)
        target = self.h.imports.get(it.path, {}).get(m.group(1)) if m else None
        if target is None or any((p, m.group(2)) in self.h.items for p in [target] + self.h.ancestors(target)):
            return False
        self.err(it.path, it.line, "wrong import", f"`{it.value}`: {target} has no `{m.group(2)}`")
        return True

    def _alias(self, it):
        """NAME := Import.NAME, where Import's file really defines NAME."""
        m = re.fullmatch(r"([A-Za-z_]\w*)\.(\w+)", it.value)
        if not m or m.group(2) != it.name:
            return False
        target = self.h.imports.get(it.path, {}).get(m.group(1))
        return target is not None and (target, it.name) in self.h.items

    def _unique_file_names(self):
        seen = {}
        for p in self.h.files["__all__"]:
            if p.endswith(".gd"):
                seen.setdefault(os.path.basename(p), []).append(p)
        for name, paths in sorted(seen.items()):
            if len(paths) > 1:
                for p in paths:
                    self.err(p, 1, "same file name",
                             f"`{name}` is also at {', '.join(q for q in paths if q != p)}; a preload of the wrong one would still load")

    def _related(self, a, o, name):
        h = self.h
        if a.path in h.ancestors(o.path) or o.path in h.ancestors(a.path):
            return True
        common = set(h.ancestors(a.path)) & set(h.ancestors(o.path))
        return any((c, name) in h.items for c in common)

    def _mentions(self, name):
        """Every place in the head commit that still uses `name`."""
        out = []
        for p, t in self.h.files.items():
            if p == "__all__":
                continue
            for n, l in enumerate(t.split("\n"), 1):
                if p.endswith(".gd"):
                    code, strings, comment = split_line(l)
                    if re.search(r"(?<![\w])" + name + r"(?!\w)", code) or name in strings:
                        out.append((p, n, "used here"))
                    elif _doc_mention(name, comment):
                        out.append((p, n, "named in a comment here"))
                elif p.endswith((".tscn", ".tres")):
                    if re.search(r'method="' + name + '"', l) or re.match(name + r"\s*=", l):
                        out.append((p, n, "used by this scene/resource"))
                elif p.endswith(DOC_FILES) and _doc_mention(name, l):
                    out.append((p, n, "named in this doc"))
        return out

    def err(self, path, line, rule, msg):
        if (path, line, rule, msg) not in self.errors:   # two removals of one name find the same places
            self.errors.append((path, line, rule, msg))

    # ---------------------------------------------------------------- problems

    def render(self):
        """The rules' part of the comment: their problems, or none."""
        if not self.errors:
            return "### ✅ Rules: no problems\n"
        out = [f"### ❌ {len(self.errors)} problem(s) from the rules: the check fails"]
        for p, line, rule, msg in self.errors:
            out.append(f"- **{rule}** · {self._loc(p, line)} · {msg}")
        return "\n".join(out) + "\n"

    def _loc(self, p, line):
        return f"[{p}:{line}]({self.link}/{p}#L{line})" if self.link else f"{p}:{line}"


def _doc_mention(name, text):
    if not text:
        return False
    if re.search(r"`" + re.escape(name) + r"(\(\))?`", text) or re.search(r"(?<!\w)" + re.escape(name) + r"\(", text):
        return True
    return "_" in name.strip("_") and re.search(r"(?<!\w)" + re.escape(name) + r"(?!\w)", text) is not None


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("base")
    ap.add_argument("head")
    ap.add_argument("--out", required=True, help="where to write the rules' part of the comment (outside the repo)")
    ap.add_argument("--link", help="file link base, e.g. https://github.com/OWNER/REPO/blob/SHA")
    a = ap.parse_args()
    base_rev = git("merge-base", a.base, a.head).strip()
    touched = [tuple(l.split("\t", 1)) for l in git("diff", "--name-status", "--no-renames", base_rev, a.head, "--").splitlines()]
    r = Review(Project(snapshot(base_rev)), Project(snapshot(a.head)), touched, a.link)
    r.check()
    with open(a.out, "w", encoding="utf-8") as f:
        f.write(r.render())
    if os.environ.get("GITHUB_ACTIONS"):
        for p, line, rule, msg in r.errors:
            print(f"::error file={p},line={line},title={rule}::{msg}")
    print(f"{len(r.errors)} problem(s)")
    return 1 if r.errors else 0


if __name__ == "__main__":
    sys.exit(main())
