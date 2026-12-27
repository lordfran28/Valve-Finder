#!/usr/bin/env python3
"""Reads every open song file under songs/ and lists what looks wrong in each.

    python3 tools/audit/audit.py [--json out.json]

Checks: bars that don't add up, notes outside the horn (below concert E3, above C6), leaps wider than a
tenth-and-a-half, short notes scattered between long ones, runs of notes outside the key, empty or doubled
parts, a title in the file that isn't the title on the page, a count of bars that isn't the one on the page.
Locked songs are skipped: they can't be read without the owner's key.
"""
import collections, json, os, re, sys, unicodedata
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import vfparse

ROOT = "songs"
LOW, HIGH, VERY_HIGH = 52, 84, 89   # concert E3, C6, F6
MAJOR = {0, 2, 4, 5, 7, 9, 11}


def fold(t):
    t = unicodedata.normalize("NFD", str(t or ""))
    t = "".join(c for c in t if not unicodedata.combining(c)).lower()
    return re.sub(r"[^a-z0-9]+", " ", t).strip()


def scale_of(fifths, mode):
    tonic = (fifths * 7) % 12
    return {(tonic + s) % 12 for s in MAJOR}, tonic


def audit_part(part, kind, exercise):
    d = collections.OrderedDict()
    ms = part["measures"]
    sounding = lambda p: p + part["transpose"]
    # bars that don't add up (MusicXML only: a MIDI file has no written bars)
    if kind == "xml":
        bad = []
        for i, m in enumerate(ms):
            if m["implicit"]:
                continue
            short_ok = (i == 0 or i == len(ms) - 1 or m["repeat_end"] or (i + 1 < len(ms) and ms[i + 1]["repeat_start"]) or m["ending"])
            if abs(m["sum"] - m["want"]) > 0.02 and not (m["sum"] < m["want"] and (short_ok or m["sum"] == 0)):
                bad.append("%s (%.3g of %.3g)" % (m["number"], m["sum"], m["want"]))
        if bad:
            d["bars"] = bad
    line = vfparse.line(part)
    if not line:
        d["empty"] = True
        return d, line
    pitches = [sounding(n[2]) for n in line]
    low = [vfparse.name(p) for p in sorted(set(pitches)) if p < LOW]
    high = [vfparse.name(p) for p in sorted(set(pitches)) if p > HIGH]
    if low and not exercise:
        d["below_range"] = low
    if high and not exercise:
        d["above_range"] = high
    # leaps
    leaps = []
    for a, b in zip(line, line[1:]):
        gap = b[0] - (a[0] + a[1])
        if abs(b[2] - a[2]) > 16 and gap < 1.0:
            leaps.append("%s-%s at %.1f" % (vfparse.name(a[2]), vfparse.name(b[2]), b[0]))
    if leaps and not exercise:
        d["leaps"] = leaps[:12]
        d["leaps_n"] = len(leaps)
    if not exercise:
        # a very short note alone between two notes four times its length or more: a slip of the transcriber
        specks = []
        for a, b, c in zip(line, line[1:], line[2:]):
            if 0 < b[1] <= 0.26 and a[1] >= 4 * b[1] and c[1] >= 4 * b[1] and a[1] >= 0.75 and c[1] >= 0.75 and (b[0] - a[0] - a[1]) < 0.3:
                specks.append("%s at %.1f" % (vfparse.name(b[2]), b[0]))
        if specks:
            d["specks"] = specks[:12]
            d["specks_n"] = len(specks)
        # notes outside the key that neither step on to a neighbour nor come back: noise, not chromatic passing notes
        if part["key"] is not None:
            scale, tonic = scale_of(part["key"], part["mode"])
            out = [i for i, n in enumerate(line) if n[2] % 12 not in scale]
            stray = []
            for i in out:
                prev = line[i - 1][2] if i else None
                nxt = line[i + 1][2] if i + 1 < len(line) else None
                stepwise = (nxt is not None and abs(nxt - line[i][2]) <= 2) or (prev is not None and abs(prev - line[i][2]) <= 1)
                if not stepwise and line[i][1] <= 0.5:
                    stray.append("%s at %.1f" % (vfparse.name(line[i][2]), line[i][0]))
            d_out = len(out) / len(line)
            if d_out > 0.25:
                d["out_of_key_share"] = round(d_out, 2)
            if stray:
                d["stray"] = stray[:12]
                d["stray_n"] = len(stray)
        # the same pitch struck again and again in tiny lengths (a held note the transcriber chopped up)
        chop = sum(1 for a, b in zip(line, line[1:]) if a[2] == b[2] and a[1] < 0.2 and b[1] < 0.2)
        if chop > 8 and chop > len(line) * 0.1:
            d["chopped"] = chop
        tiny = sum(1 for n in line if 0 < n[1] < 0.2)
        if tiny > len(line) * 0.15 and tiny > 6:
            d["tiny_notes"] = tiny
        zero = sum(1 for n in line if n[1] <= 0)
        if zero:
            d["zero_length"] = zero
    if part.get("poly"):
        if part["poly"] > len(line) * 0.2:
            d["chords_in_midi"] = part["poly"]
    return d, line


def audit_file(path, side):
    out = collections.OrderedDict()
    try:
        s = vfparse.read(path)
    except Exception as e:
        return {"unreadable": str(e)[:120]}, None
    cat = side.get("category") or ""
    exercise = cat in ("arban", "clarke", "warmup")
    if not s["parts"]:
        return {"no_notes": True}, s
    if s["empty_parts"]:
        out["empty_parts"] = s["empty_parts"]
    lines = []
    want = (side.get("settings") or {}).get("part") or 0
    for i, p in enumerate(s["parts"]):
        d, line = audit_part(p, s["kind"], exercise)
        lines.append(tuple((round(n[0], 2), n[2]) for n in line))
        if d and (i == want or len(s["parts"]) == 1 or exercise):
            for k, v in d.items():
                out[k if i == want or len(s["parts"]) == 1 else "part%d_%s" % (i + 1, k)] = v
    if len(lines) > 1 and not exercise:
        for i in range(len(lines)):
            for j in range(i + 1, len(lines)):
                if lines[i] and lines[i] == lines[j]:
                    out.setdefault("doubled_parts", []).append("%d=%d" % (i + 1, j + 1))
    if isinstance(want, int) and want >= len(s["parts"]):
        out["part_setting_out_of_range"] = want
    # the title inside the file against the page's title
    if s["title"] and side.get("title"):
        a, b = fold(s["title"]), fold(side["title"])
        ta, tb = set(a.split()), set(b.split())
        if a and b and not (ta & tb) and not exercise:
            out["title_differs"] = "%s / %s" % (s["title"], side["title"])
    units = side.get("units")
    if s["kind"] == "xml" and isinstance(units, dict) and isinstance(units.get("count"), int) and (side.get("settings") or {}).get("repeats") is not True:
        nb = len(s["parts"][min(want, len(s["parts"]) - 1)]["measures"])
        if abs(nb - units["count"]) > 1:
            out["bar_count"] = "%d in the file, %d on the page" % (nb, units["count"])
    return out, s


def songs():
    for folder, dirs, files in os.walk(ROOT):
        dirs[:] = sorted(d for d in dirs if not d.startswith("."))
        for name in sorted(files):
            if name.lower().endswith((".musicxml", ".xml", ".mxl", ".mid", ".midi")):
                yield os.path.join(folder, name)


def main():
    report, kinds, n = collections.OrderedDict(), collections.Counter(), 0
    for path in songs():
        side = {}
        if os.path.exists(path + ".vf.json"):
            try:
                side = json.load(open(path + ".vf.json", encoding="utf-8")) or {}
            except ValueError:
                side = {"_bad_sidecar": True}
        else:
            side = {"_no_sidecar": True}
        n += 1
        d, s = audit_file(path, side)
        if side.get("_bad_sidecar"):
            d["bad_sidecar"] = True
        if d:
            report[path] = d
            for k in d:
                kinds[re.sub(r"^part\d+_", "", k)] += 1
    print("%d open songs read, %d with something to look at" % (n, len(report)))
    for k, v in kinds.most_common():
        print("  %-28s %d" % (k, v))
    if "--json" in sys.argv:
        json.dump(report, open(sys.argv[sys.argv.index("--json") + 1], "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    else:
        for p, d in report.items():
            print(p)
            for k, v in d.items():
                print("   %s: %s" % (k, v))


if __name__ == "__main__":
    main()
