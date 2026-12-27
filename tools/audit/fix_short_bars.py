#!/usr/bin/env python3
"""Marks bars that are written short on purpose (a pickup, a bar cut in two at a repeat or a line end) with
implicit="yes", so the page plays them at their true length and doesn't fill them out with silence.

    python3 tools/audit/fix_short_bars.py FILE... [--write]
"""
import os, re, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import vfparse


def fix(path, write):
    s = vfparse.read(path)
    if not s["parts"]:
        return []
    ms = s["parts"][0]["measures"]
    def short(i):
        return 0 <= i < len(ms) and not ms[i]["implicit"] and 0 < ms[i]["sum"] < ms[i]["want"] - 0.02
    first = next((i for i, m in enumerate(ms) if m["notes"] or m["sum"] > 0), 0)
    mark = []
    for i, m in enumerate(ms):
        if not short(i):
            continue
        whole = lambda a, b: abs(ms[a]["sum"] + ms[b]["sum"] - m["want"]) < 0.02
        pair = (short(i + 1) and whole(i, i + 1)) or (short(i - 1) and whole(i - 1, i))
        edge = m["repeat_end"] or m["repeat_start"] or (i + 1 < len(ms) and ms[i + 1]["repeat_start"]) or (i > 0 and ms[i - 1]["repeat_end"])
        if i == first or pair or edge:
            mark.append(m["number"])
    if mark and write:
        text = open(path, encoding="utf-8").read()
        a = text.index("<part ")
        b = text.index("</part>", a)
        body = text[a:b]
        for num in mark:
            body, n = re.subn(r'<measure(?![^>]*implicit=)([^>]*\bnumber="%s"[^>]*)>' % re.escape(num), r'<measure\1 implicit="yes">', body, count=1)
        open(path, "w", encoding="utf-8").write(text[:a] + body + text[b:])
    return mark


if __name__ == "__main__":
    write = "--write" in sys.argv
    for f in sys.argv[1:]:
        if f.startswith("--"):
            continue
        m = fix(f, write)
        if m:
            print("%s: bars %s" % (f, ", ".join(m)))
