# Git diff cases

Each case is its own pull request into `main`, one at a time. The next one is opened only after
the last one is checked. Every PR runs two checks:

- **Review map**: draws the map comment from git's diff.
- **Posted map matches git**: downloads the comment, has GitHub draw it, and checks both against
  git with `tools/review/verify_map.py`. Its log also prints the exact `git diff` it reads.

How to check one case:

1. **Files changed tab**: each `.gd` file's `+` / `−` counts, and its red and green lines.
2. **Checks → Posted map matches git → "Print the git diff the check reads"**: the same lines,
   with line numbers in each `@@` header.
3. **The map comment**: every red and green line is in an entry, at the same line.
4. **Checks → Posted map matches git → "Check both against git"**: ✅ and the number of lines.

| # | Case | What git's diff has | PR |
|---|---|---|---|
| 1 | Lines added inside an existing file | `+` lines only | |
| 2 | Lines removed from an existing file | `-` lines only | |
| 3 | One line changed | a `-` and a `+` for the same line | |
| 4 | A new file | every line `+`, `--- /dev/null` | |
| 5 | A deleted file | every line `-`, `+++ /dev/null` | |
| 6 | A file renamed, content unchanged | the old file all `-`, the new one all `+` (renames aren't paired) | |
| 7 | A file renamed and changed | the same, with the changed lines | |
| 8 | Last line with no newline at the end | `\ No newline at end of file` | |
| 9 | A removed line starting with `--` and an added one starting with `++` (inside a multi-line string) | lines that look like file headers | |
| 10 | Only spaces at the end of a line changed | a `-` and a `+` that look the same | |
| 11 | Only indentation changed (tab to spaces) | a `-` and a `+` that differ only at the start | |
| 12 | Only blank lines added and removed | `+` / `-` lines with no text | |
| 13 | A file name with spaces | the name in the diff header | |
| 14 | A file name with non-English letters | the name, which git may put in quotes | |
| 15 | Windows line endings (CRLF) | lines ending in `\r` | |
| 16 | An empty file added | no lines at all | |
| 17 | Code moved from one file to another unchanged | `-` in one file, `+` in the other | |
| 18 | A new function next to an identical one | git may pick either copy as the new one | |
| 19 | A whole file rewritten | one big `-` block and one big `+` block | |
