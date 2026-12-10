"""Pushes junk into the posted map and shows verify_map.py ignores it, as long as it's outside the blocks.

    python inject_check.py BASE HEAD COMMENT_FILE [SEED]

1. outside blocks   junk (text, HTML, Markdown, look-alike markers, unmarked code blocks, emoji) put
                    before EVERY line that isn't inside a marked block, including right above each
                    marker and right after each closing fence: the result must be the same as the
                    real comment's.
2. inside a block   one junk line put between a marker and its fence, or between two rows: must fail,
                    because then the map itself is broken.
Fails if anything outside changed the result, or anything inside didn't.
"""
import os
import random
import sys

from verify_map import MARK, git, verify

JUNK = [
    "Lorem ipsum dolor sit amet, + const SPEED := 6.0",
    "### A heading",
    "- [ ] a task box",
    "> a quote with `code`",
    "---",
    "| a | b |\n|---|---|\n| + extends Node | - x |",
    "<details><summary>more</summary>",
    "</details>",
    "<table><tr><td>+ print(1)</td></tr></table>",
    '<img src="x.png" alt="picture">',
    "<!-- tick:0123456789ab -->",
    "<!-- map-file game/main.gd -->",
    '<!-- map-checker [["+", "game/main.gd", 4, 0, 1]] -->',                     # look-alike name
    'text before <!-- map-check [["+", "game/main.gd", 4, 0, 1]] --> text after',  # not a whole line
    '<!-- map-check [["+", "game/main.gd", 4, 0, 1]]',                            # never closed
    "```diff\n+ const SPEED := 6.0\n- const JUMP := 8.0\n```",                    # a block with no marker
    "```gdscript\nfunc fake() -> void:\n\tpass\n```",
    "   \t   ",
    "😀 ünïcödé ✅ ❌ → ←",
    "x" * 500,
]


def inside_blocks(lines):
    """Lines from each marker to its closing fence."""
    taken = set()
    for i, l in enumerate(lines):
        if MARK.match(l):
            indent = lines[i + 1][:len(lines[i + 1]) - len(lines[i + 1].lstrip())]
            end = next(k for k in range(i + 2, len(lines)) if lines[k] == indent + "```")
            taken.update(range(i + 1, end + 1))          # the marker itself can have junk above it
    return taken


def main():
    base, head, path = sys.argv[1:4]
    rng = random.Random(int(sys.argv[4]) if len(sys.argv) > 4 else 1)
    base = git("merge-base", base, head).strip()
    with open(path, encoding="utf-8") as f:
        real = f.read().split("\n")
    want, total = verify(base, head, "\n".join(real))
    print(f"the real comment: {len(real)} lines, {total} changed line(s) in git, {len(want)} problem(s)")
    bad = 0

    # 1. junk before every line outside the blocks
    taken = inside_blocks(real)
    out, added = [], 0
    for k, l in enumerate(real):
        if k not in taken:
            for _ in range(rng.randint(1, 3)):
                out += rng.choice(JUNK).split("\n")
                added += 1
        out.append(l)
    if os.environ.get("JUNK_OUT"):                       # keep the junk comment, to look at
        with open(os.environ["JUNK_OUT"], "w", encoding="utf-8") as f:
            f.write("\n".join(out))
    got, _ = verify(base, head, "\n".join(out))
    same = got == want
    bad += not same
    print(f"\n1. {added} pieces of junk put before all {len(real) - len(taken)} lines outside the blocks "
          f"({len(out)} lines now)")
    print("   a sample, around the first marker:")
    first = next(k for k, l in enumerate(out) if MARK.match(l))
    print("\n".join("     | " + l[:90] for l in out[max(0, first - 6):first + 6]))
    print(f"   {'✅ same result as the real comment' if same else '❌ result changed'}: "
          f"{len(got)} problem(s)")
    for p in got:
        print(f"     -> {p[2]} · {p[0]}:{p[1]} · {p[3]}")

    # 2. one junk line inside a block: between a marker and its fence, then between two rows
    markers = [k for k, l in enumerate(real) if MARK.match(l)]
    i = max(markers, key=lambda k: sum(c for *_, c in __import__("json").loads(MARK.match(real[k]).group(1))))
    indent = real[i + 1][:len(real[i + 1]) - len(real[i + 1].lstrip())]
    end = next(k for k in range(i + 2, len(real)) if real[k] == indent + "```")
    for title, at, gap in (("between a marker and its fence", i + 1, False),
                           ("between the block's first two changed rows", i + 3, False),
                           ("after the block's last row (known gap: unmarked rows aren't checked)", end, True)):
        lines = real[:at] + [indent + "  some junk"] + real[at:]
        try:
            got, _ = verify(base, head, "\n".join(lines))
        except Exception as e:                  # verify_map.py crashing exits with 1: the check fails
            got = [("verify_map.py", "-", "crashed", f"{type(e).__name__}: the block's end can't be found")]
        failed = bool(got)
        print(f"\n2. one junk line {title}")
        print("\n".join("     | " + l[:90] for l in lines[i:end + 2]))
        if gap:
            print(f"   {'⚠️ passes: it shows as an extra unchanged line; no changed line is lost or altered' if not failed else 'fails'}")
            continue
        bad += not failed
        print(f"   {'✅ fails, as it must (the map itself is broken)' if failed else '❌ passed'}")
        for p in got[:3]:
            print(f"     -> {p[2]} · {p[0]}:{p[1]} · {p[3]}")
    print(f"\n{'✅ junk outside the blocks is ignored; junk inside them fails' if not bad else f'❌ {bad} problem(s)'}")
    sys.exit(1 if bad else 0)


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    main()
