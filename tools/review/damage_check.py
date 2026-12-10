"""Damages the posted map on purpose and shows verify_map.py catching it.

    python damage_check.py BASE HEAD COMMENT_FILE

For every ```diff block with a hidden marker in the comment, two damaged copies of the whole comment:
1. row removed    its last marked row taken out (marker left as it was): must fail with
                  "not in map" for that line
2. out of order   when one side (+ or -) has 2 or more rows: its first and last rows swapped, and the
                  marker rewritten so each row still points at the line it shows: must fail with
                  "out of order"
Each copy is checked by verify_map.verify, exactly as the real check does. Prints each damaged block
and what the checker said. Fails if any damaged copy passes.
"""
import json
import re
import sys

from verify_map import MARK, git, verify


def blocks(lines):
    """(marker line, first row, closing fence) of every marked ```diff block."""
    for i, l in enumerate(lines):
        if MARK.match(l) and lines[i + 1].strip() == "```diff":
            indent = lines[i + 1][:len(lines[i + 1]) - len(lines[i + 1].lstrip())]
            yield i, i + 2, next(k for k in range(i + 2, len(lines)) if lines[k] == indent + "```")


def report(title, lines, i, end, problems, rule):
    print(f"\n{title}")
    print("\n".join("    " + l.strip() for l in lines[i + 1:end + 1]))
    for path, n, r, msg in problems:
        print(f"  -> {r} · {path}:{n} · {msg}")
    caught = any(r == rule for _, _, r, _ in problems)
    print(f"  {'✅ caught' if caught else '❌ NOT caught'} ({rule})")
    return caught


def main():
    base, head, path = sys.argv[1:4]
    base = git("merge-base", base, head).strip()
    with open(path, encoding="utf-8") as f:
        real = f.read().split("\n")
    missed = 0
    for i, start, end in list(blocks(real)):
        marks = json.loads(MARK.match(real[i]).group(1))
        claims = {row + k: (s, p, n + k) for s, p, n, row, count in marks for k in range(count)}
        name = f"{claims[min(claims)][1]}:{claims[min(claims)][2]}"
        print(f"\n==================== block at {name} ({len(claims)} marked row(s)) ====================")

        # 1. its last marked row removed
        row = max(claims)
        lines = real[:start + row] + real[start + row + 1:]
        problems, _ = verify(base, head, "\n".join(lines))
        missed += not report(f"1. row removed: `{real[start + row].strip()}`", lines, i, end - 1, problems, "not in map")

        # 2. out of order: one side's first and last rows swapped, marker rewritten to follow them
        for side in "-+":
            rows = sorted(r for r, (s, _, _) in claims.items() if s == side)
            if len(rows) < 2:
                continue
            a, b = rows[0], rows[-1]
            swapped = dict(claims)
            swapped[a], swapped[b] = claims[b], claims[a]
            indent = real[i][:len(real[i]) - len(real[i].lstrip())]
            marker = f"{indent}<!-- map-check {json.dumps([[s, p, n, r, 1] for r, (s, p, n) in sorted(swapped.items())])} -->"
            body = real[start:end]
            body[a], body[b] = body[b], body[a]
            lines = real[:i] + [marker] + real[i + 1:start] + body + real[end:]
            problems, _ = verify(base, head, "\n".join(lines))
            missed += not report(f"2. out of order: `{real[start + a].strip()}` and `{real[start + b].strip()}` swapped, "
                                 "marker rewritten", lines, i, end, problems, "out of order")
            break
    print(f"\n{'✅ every damaged copy was caught' if not missed else f'❌ {missed} damaged copy(ies) passed'}")
    sys.exit(1 if missed else 0)


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    main()
