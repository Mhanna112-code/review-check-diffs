# Walkthrough: every kind of change, and where the review map shows it

`walk/` changes once for each case. Each kind of thing has its own file with the same four
functions, so each case has the same place in every file:

| Function | Changed in this PR? | So what it names shows... |
|---|---|---|
| `_ready()` | no (Godot calls it) | never shown |
| `<kind>_untouched()` | no | the things only it names stand **on their own** ("alone") |
| `<kind>_direct()` | yes; nothing changed calls it | at the top, with what it names **under it** |
| `<kind>_top()` → `<kind>_chain()` | both yes | `_chain` under `_top`, and what `_chain` names **under `_chain`** (two levels down) |

## 1. Each kind × new / modified / removed × where it shows

The same table for `vars.gd` (`var_…`), `consts.gd` (`CONST_…`), `preloads.gd` (`Preload…`),
`signals.gd` (`signal_…`), `enums.gd` (`Enum…`) and `funcs.gd` (`fn_…`):

| Name ends in | Change | Where it shows in Changes |
|---|---|---|
| `_new_direct` / `NewDirect` | new | under `<kind>_direct` |
| `_modified_direct` | modified | under `<kind>_direct` |
| `_removed_direct` | removed (`_direct` stopped naming it) | under `<kind>_direct` |
| `_new_chain` | new | under `<kind>_chain`, under `<kind>_top` |
| `_modified_chain` | modified | under `<kind>_chain`, under `<kind>_top` |
| `_removed_chain` | removed | under `<kind>_chain`, under `<kind>_top` |
| `_modified_alone` | modified; only unchanged code names it | on its own |
| `_removed_alone` | removed; nothing named it | on its own |

A new value can't stand alone through code (unchanged code can't name something new), so the two
"new, on its own" cases are:

| Case | Where it shows |
|---|---|
| `var_new_scene_only`: an `@export var` only `stand.tscn` sets | on its own, "Also used by: walk/stand.tscn" |
| `_exit_tree` in `funcs.gd`: new, Godot calls it | on its own |
| `_input` in `funcs.gd`: removed, only Godot called it | on its own |

What "modified" means per kind: a var's or const's value, a preload's file, a signal's parameter,
an enum's values, a function's body.

## 2. What each entry shows

| Entry | Its code |
|---|---|
| modified | the whole thing with only the changed lines marked `-` / `+`; a function also has **Code now** (just the code, no marks) |
| new | every line `+` |
| removed | every line `-`, linked to its old line |
| on its own / under a function | a checkbox, then the things it uses in **Variables (n)** and **Functions (n)** toggles |

## 3. Everything else (`extras.gd`, `new_home.gd`, `old_home.gd`)

| Case | Where it shows |
|---|---|
| `extras_shared`: modified, called by two changed functions | under `extras_first` **and** `extras_second`; one tick for both copies |
| `extras_pick`: new, only a variable holds it | on its own, "Also used by: var extras_pick_handler" |
| `extras_named_in_string`: new, only `call("…")` names it | on its own, "Also used by: … in a string in extras_second" |
| `extras_note`: only a comment inside it changed | on its own, modified |
| `extras_doc`: only its `##` line changed | on its own, modified |
| `extras.gd`'s `class_name` and file `##` lines | "lines outside functions and members" |
| `wrap_gift`: moved from `old_home.gd` to `new_home.gd`, unchanged | **not in Changes.** Files: `old_home.gd removed`, then just "Moved to walk/new_home.gd" |
| `tag_price`: moved and changed | under `new_home.gd`'s `_ready`, "moved from walk/old_home.gd" |
| `WRAP_COST`: a constant moved and changed (2 → 3) | under `new_home.gd`'s `_ready`, "moved from walk/old_home.gd" |
| `old_only`: deleted with its file, not moved | on its own, removed |
| `_ready` and `GIFT_LIMIT`, new in the new file | `_ready` on its own (Godot calls it), `GIFT_LIMIT` under it |

## 4. Files

Every changed file with new / modified / removed. Under each file: **Functions (n)** and
**Variables (n)** (signals, enums, constants and preloads count as Variables), closed until
clicked. They list that file's **new, modified and removed** things (not code that only moved),
each with a checkbox, its tag and a link (a removed one links into the version before the PR), no
code. `new_home.gd` (a new file) lists two modified things that moved in and changed;
`old_home.gd` (removed) lists the function it deleted. The checkbox is
the same one as that thing's entry in Changes: tick it in either place and both are ticked. Under
a file code moved out of: one line, "Moved to …", nothing under it. `stand.tscn` (not a script)
is listed; its diff is in the Files changed tab.

## 5. Ticks

* Ticking a box ticks every copy (Files and Changes, or two callers) within seconds
  (`review-ticks.yml`).
* A push keeps every tick whose code didn't change, and clears the tick of anything whose code did.

## 6. The checks

* **Review map:** every changed `.gd` line is in the map, every changed file in Files.
* **Posted map matches git:** `verify_map.py` reads the posted comment; moved lines are checked as
  pairs with the same text before and after.
