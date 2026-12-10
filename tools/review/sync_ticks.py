"""Ticking (or unticking) one copy of an entry in the review-map comment does the same to every
copy: copies share a tick ID. Run by .github/workflows/review-ticks.yml when someone edits the
comment (clicking a checkbox is an edit).

    python sync_ticks.py EVENT_JSON     prints the new comment body, or nothing when no copy changes
"""
import json
import re
import sys

TICK = re.compile(r"^(\s*- \[)([ xX])(\] <!-- tick:(\w+) -->)", re.M)


def boxes(body):
    return [(m.group(4), m.group(2) != " ") for m in TICK.finditer(body or "")]


def sync(old, new):
    """`new` with every copy of each just-clicked entry set like the copy that was clicked; None
    when nothing needs changing (or the edit was more than checkbox clicks)."""
    before, after = boxes(old), boxes(new)
    if [i for i, _ in before] != [i for i, _ in after]:
        return None
    clicked = {i: now for (i, was), (_, now) in zip(before, after) if was != now}
    if not clicked:
        return None
    out = TICK.sub(lambda m: m.group(1) + ("x" if clicked[m.group(4)] else " ") + m.group(3)
                   if m.group(4) in clicked else m.group(0), new)
    return out if out != new else None


def main():
    with open(sys.argv[1], encoding="utf-8") as f:
        event = json.load(f)
    old = (event.get("changes", {}).get("body") or {}).get("from", "")
    out = sync(old, event["comment"]["body"])
    if out is not None:
        sys.stdout.reconfigure(encoding="utf-8")
        sys.stdout.write(out)


if __name__ == "__main__":
    main()
