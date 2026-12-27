#!/usr/bin/env python3
"""Bars the page plays too long because the file steps back (<backup>) to write a second voice.

The page reads the first voice and counts every voiceless <forward>, also those that belong to the second
voice after a <backup>, so such a bar grows by the second voice's gaps. This rewrites those bars with the
first voice alone, every note where it was; the second voice (another verse's rhythm, an ossia) was never
shown. Other bars are not touched.

    python3 tools/audit/fix_backup.py [--write]
"""
import os, re, sys
import xml.etree.ElementTree as ET


def first_voice_of(part):
    for n in part.iter("note"):
        return (n.findtext("voice") or "1").strip()
    return "1"


def page_sum(m, fv, div):
    t = 0.0
    for el in m:
        if el.tag == "forward":
            v = el.findtext("voice")
            if v is None or v.strip() == fv:
                t += float(el.findtext("duration") or 0)
        elif el.tag == "note":
            if (el.findtext("voice") or "1").strip() != fv or el.find("grace") is not None or el.find("chord") is not None:
                continue
            t += float(el.findtext("duration") or 0)
    return t


def true_voice(m, fv):
    """The first voice's notes with their real onsets, and the bar's real length (all in divisions)."""
    t, end, items = 0.0, 0.0, []
    for el in m:
        if el.tag == "backup":
            t -= float(el.findtext("duration") or 0)
        elif el.tag == "forward":
            t += float(el.findtext("duration") or 0)
        elif el.tag == "note":
            d = 0.0 if el.find("grace") is not None else float(el.findtext("duration") or 0)
            if el.find("chord") is not None:
                if (el.findtext("voice") or "1").strip() == fv:
                    items.append((None, el))
                continue
            if (el.findtext("voice") or "1").strip() == fv:
                items.append((t, el))
            t += d
        end = max(end, t)
    return items, end


def fix_file(path, write):
    text = open(path, encoding="utf-8").read()
    if "<backup" not in text:
        return 0
    tree = ET.ElementTree(ET.fromstring(text))
    root = tree.getroot()
    changed = 0
    for part in root.findall("part"):
        fv = first_voice_of(part)
        for m in part.findall("measure"):
            if m.find("backup") is None:
                continue
            items, end = true_voice(m, fv)
            real = max([t + (0 if el.find("grace") is not None else float(el.findtext("duration") or 0)) for t, el in items if t is not None] or [0])
            if abs(page_sum(m, fv, 1) - real) < 1e-6 and abs(real - end) < 1e-6:
                continue
            # rebuild: what isn't a note, backup or forward keeps its place among the first voice's notes
            new, t = [], 0.0
            keep_first = [el for el in m if el.tag not in ("note", "backup", "forward")]
            seen_note = False
            head = []
            for el in m:
                if el.tag in ("note", "backup", "forward"):
                    break
                head.append(el)
            tail = [el for el in keep_first if el not in head and el.tag == "barline"]
            mid = [el for el in keep_first if el not in head and el not in tail]
            new += head + mid
            for at, el in items:
                if at is not None and at - t > 1e-6:
                    f = ET.Element("forward")
                    ET.SubElement(f, "duration").text = fmt(at - t)
                    ET.SubElement(f, "voice").text = fv
                    new.append(f)
                    t = at
                new.append(el)
                if at is not None and el.find("grace") is None:
                    t = at + float(el.findtext("duration") or 0)
            if end - t > 1e-6:
                f = ET.Element("forward")
                ET.SubElement(f, "duration").text = fmt(end - t)
                ET.SubElement(f, "voice").text = fv
                new.append(f)
            new += tail
            for el in list(m):
                m.remove(el)
            for el in new:
                m.append(el)
            changed += 1
    if changed and write:
        head = re.match(r"\s*(<\?xml[^>]*\?>\s*)?(<!DOCTYPE[^>]*>\s*)?", text).group(0)
        open(path, "w", encoding="utf-8").write((head or '<?xml version="1.0" encoding="UTF-8"?>\n') + ET.tostring(root, encoding="unicode") + "\n")
    return changed


def fmt(x):
    return str(int(round(x))) if abs(x - round(x)) < 1e-6 else ("%.4f" % x)


def main():
    write = "--write" in sys.argv
    n = files = 0
    for folder, dirs, names in os.walk("songs"):
        for name in sorted(names):
            if name.lower().endswith((".musicxml", ".xml")):
                p = os.path.join(folder, name)
                try:
                    c = fix_file(p, write)
                except ET.ParseError:
                    continue
                if c:
                    files += 1
                    n += c
                    print("%3d bars  %s" % (c, p[6:]))
    print("%d bars in %d songs%s" % (n, files, "" if write else " would be rewritten"))


if __name__ == "__main__":
    main()
