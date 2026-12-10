# Git diff cases

Each case is its own pull request into `main`, one at a time. The next one is opened only after
the last one is checked. Every PR runs two checks:

- **Review map**: draws the map comment from git's diff.
- **Posted map matches git**: downloads the comment and checks its lines against git with
  `tools/review/verify_map.py`: all of git's changed lines, nothing else, in order. Its log also prints the exact `git diff` it reads.

How to check one case:

1. **Files changed tab**: each `.gd` file's `+` / `−` counts, and its red and green lines.
2. **Checks → Posted map matches git → "Print the git diff the check reads"**: the same lines,
   with line numbers in each `@@` header.
3. **The map comment**: every red and green line is in an entry, at the same line.
4. **Checks → Posted map matches git → "Check the map's lines against git"**: ✅ and the number of lines.

| # | Case | What git's diff has | PR |
|---|---|---|---|
| 1 | In one file: 2 lines added, 2 changed, 2 removed, each in a different place | `+` only, `-` and `+`, `-` only | |
| 2 | A new file with 1 line | every line `+`, `--- /dev/null` | |
| 3 | A deleted file | every line `-`, `+++ /dev/null` | |
| 4 | A file renamed, content unchanged | the old file all `-`, the new one all `+` (renames aren't paired) | |
| 5 | A file renamed and changed | the same, with the changed lines | |
| 6 | Last line with no newline at the end | `\ No newline at end of file` | |
| 7 | A removed line starting with `--` and an added one starting with `++` (inside a multi-line string) | lines that look like file headers | |
| 8 | Only spaces at the end of a line changed | a `-` and a `+` that look the same | |
| 9 | Only indentation changed (tab to spaces) | a `-` and a `+` that differ only at the start | |
| 10 | Only blank lines added and removed | `+` / `-` lines with no text | |
| 11 | A file name with spaces | the name in the diff header | |
| 12 | A file name with non-English letters | the name, which git may put in quotes | |
| 13 | Windows line endings (CRLF) | lines ending in `\r` | |
| 14 | An empty file added | no lines at all | |
| 15 | Code moved from one file to another unchanged | `-` in one file, `+` in the other | |
| 16 | A new function next to an identical one | git may pick either copy as the new one | |
| 17 | A whole file rewritten | one big `-` block and one big `+` block | |
