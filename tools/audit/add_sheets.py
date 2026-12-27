#!/usr/bin/env python3
"""Adds public-domain lead sheets to Take 2 as open songs: the melody alone, as printed.

    python3 tools/audit/add_sheets.py LIST.json [--write]

LIST.json is a list of {"title", "path" (an OpenEWLD sheet), "authors"}; tools/audit/pd_list.py makes it. The
melody is taken from the Wikifonia file of the same tune where that agrees with the OpenEWLD copy (OpenEWLD is
that file after a program took its empty bars out), and from OpenEWLD otherwise.
"""
import collections, datetime, json, os, re, sys, unicodedata
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import titles, vfparse, compare, fromsheet

OUT = "songs/Take 2"
LOW, HIGH = 52, 86      # concert E3 and D6: a sheet outside this is moved by octaves into the horn


def slug(text):
    text = unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode()
    return re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-") or "song"


def file_name(title):
    t = title.replace("/", "-").replace(":", ",").replace("?", "").replace('"', "'").replace("*", "").replace("<", "").replace(">", "").replace("|", "-").replace("\\", "-")
    return re.sub(r"\s+", " ", t).strip(" .")


def best_source(e, wiki_by):
    """The Wikifonia file this OpenEWLD sheet was made from, if its melody is the same."""
    a = vfparse.read(e["path"], True)["parts"][0]
    la = compare.pcs(vfparse.line(a, False))
    for w in wiki_by.get(e["tune"], []):
        try:
            b = vfparse.read(w["path"], True)["parts"][0]
        except Exception:
            continue
        lb = compare.pcs(vfparse.line(b, False))
        if la == lb:
            return w["path"], "Wikifonia"
    return e["path"], "OpenEWLD"


def mode_of(part, fifths, declared):
    line = vfparse.line(part, True)
    if not line:
        return declared or "major"
    last = line[-1][2] % 12
    major, minor = (fifths * 7) % 12, (fifths * 7 + 9) % 12
    if last == minor:
        return "minor"
    if last == major:
        return "major"
    return declared or "major"


def tempo_of(path):
    root = vfparse.xml_root(path)
    for s in root.iter("sound"):
        if s.get("tempo"):
            try:
                t = round(float(s.get("tempo")))
                if 40 <= t <= 260:
                    return t
            except ValueError:
                pass
    for m in root.iter("per-minute"):
        try:
            t = round(float(re.sub(r"[^0-9.]", "", m.text or "")))
            if 40 <= t <= 260:
                return t
        except ValueError:
            pass
    return None


def authors_text(e):
    names = []
    for a in e.get("authors", []):
        n = re.sub(r"\s*\[\d+\]", "", a if isinstance(a, str) else a.get("name") or "").strip()
        if n == "[Traditional]":
            n = "Traditional"
        if n and n not in names:
            names.append(n)
    return ", ".join(names)


def make(e, wiki_by, used_ids, write):
    if e.get("wikifonia"):          # a tune OpenEWLD doesn't hold: the Wikifonia file itself
        path, src = e["wikifonia"], "Wikifonia only"
    else:
        path, src = best_source(e, wiki_by)
    sheet = vfparse.read(path, True)
    part = sheet["parts"][0]
    line = vfparse.line(part, True)
    if len(line) < 12:
        return None, "too short to be a tune (%d notes)" % len(line)
    lo, hi = min(n[2] for n in line), max(n[2] for n in line)
    shift = 0
    while lo + shift < LOW:
        shift += 12
    while hi + shift > HIGH and lo + shift - 12 >= LOW:
        shift -= 12
    if hi + shift > HIGH + 3:
        return None, "runs %s to %s, wider than the horn" % (vfparse.name(lo), vfparse.name(hi))
    title = e["title"]
    composer = authors_text(e)
    tempo = tempo_of(path) or 100
    xml, info = fromsheet.build(path, shift, title, composer, tempo=tempo, unfold=False)
    tmp = "/tmp/_new.musicxml"
    open(tmp, "w", encoding="utf-8").write(xml)
    new = vfparse.read(tmp)["parts"][0]
    ms = new["measures"]
    bad = [m["number"] for i, m in enumerate(ms) if not m["implicit"] and abs(m["sum"] - m["want"]) > 0.02 and m["sum"] > 0]
    if len(bad) > 2:
        return None, "the sheet's bars don't add up (%s)" % ", ".join(bad[:6])
    if [(round(n[1], 4), n[2]) for n in vfparse.line(new, True)] != [(round(n[1], 4), n[2] + shift) for n in line]:
        return None, "the written file doesn't read back as the sheet"
    # a sheet written without its key signature (every flat as an accidental): name and sign the key the notes are in
    played = vfparse.line(new, True)
    def outside(k):
        scale = {((k * 7) % 12 + x) % 12 for x in (0, 2, 4, 5, 7, 9, 11)}
        return sum(1 for n in played if n[2] % 12 not in scale) / len(played)
    if outside(info["fifths"]) > 0.2:
        fits = [k for k in range(-6, 7) if outside(k) < 0.03 and played[-1][2] % 12 in ((k * 7) % 12, (k * 7 + 9) % 12)]
        if len(fits) == 1:
            xml = xml.replace("<fifths>%d</fifths>" % info["fifths"], "<fifths>%d</fifths>" % fits[0], 1)
            info["fifths"] = fits[0]
    mode = mode_of(new, info["fifths"], info["mode"])
    key = fromsheet.key_name(info["fifths"], mode)
    sid = "take2-sheet-" + slug(title)
    n = 2
    while sid in used_ids:
        sid = "take2-sheet-%s-%d" % (slug(title), n)
        n += 1
    used_ids.add(sid)
    now = datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    facts = []
    if composer:
        facts.append(["Song", composer])
    facts += [["Melody", "The published lead sheet, note for note; the words and chords are left off"],
              ["Key", key + " concert"],
              ["Range", "%s to %s concert" % (vfparse.name(lo + shift), vfparse.name(hi + shift))]]
    if info.get("time"):
        facts.append(["Meter", info["time"]])
    facts.append(["Form", "%d bars as printed" % info["bars"]])
    if shift:
        facts.append(["Octave", "%s than printed, to sit on the horn" % ("An octave higher" if shift == 12 else "An octave lower" if shift == -12 else "Two octaves higher" if shift == 24 else "Moved by octaves")])
    if e.get("year"):
        facts.append(["Published", str(e["year"])]) if e.get("wikifonia") else None
    facts.append(["Source", "Lead sheet from the Wikifonia collection" + ("" if e.get("wikifonia") else ", as kept in OpenEWLD, the public-domain lead sheets")])
    side = {"app": "Valve Finder", "version": 2, "id": sid, "title": title, "category": "take-two", "kind": "MusicXML", "addedAt": now, "updatedAt": now,
            "units": {"count": info["bars"], "unit": "Bar"},
            "settings": {"part": 0, "pitch": "auto", "oct": "0", "tempo": tempo, "repeats": True, "join": False, "alts": False},
            "notes": None,
            "details": {"title": title, "lead": "%s, the tune as the published lead sheet has it: the melody alone, plain, in %s. Nothing is added and nothing is read from a record." % (title, key), "facts": facts}}
    out = os.path.join(OUT, file_name(title) + ".musicxml")
    if os.path.exists(out):
        if "--again" not in sys.argv:
            return None, "a file of this name is already there"
        # written again by a later version of this tool: the page keeps its id and its date
        old = json.load(open(out + ".vf.json", encoding="utf-8"))
        used_ids.discard(sid)
        sid = side["id"] = old["id"]
        side["addedAt"] = old["addedAt"]
    if write:
        open(out, "w", encoding="utf-8").write(xml)
        json.dump(side, open(out + ".vf.json", "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    return {"file": out, "id": sid, "title": title, "key": key, "bars": info["bars"], "notes": len(line), "shift": shift, "from": src,
            "range": [vfparse.name(lo + shift), vfparse.name(hi + shift)], "bad_bars": bad}, ""


def main():
    todo = json.load(open(sys.argv[1], encoding="utf-8"))
    write = "--write" in sys.argv
    wiki_by = collections.defaultdict(list)
    for w in titles.wikifonia_sheets():
        wiki_by[w["tune"]].append(w)
    used = {s["id"] for s in json.load(open("songs/index.json", encoding="utf-8"))["songs"]}
    done, skipped = [], []
    for e in todo:
        e["tune"] = titles.tune(e.get("sheet_title") or e["title"])
        try:
            r, why = make(e, wiki_by, used, write)
        except Exception as x:
            r, why = None, "could not be written: %s" % x
        if r:
            done.append(r)
        else:
            skipped.append({"title": e["title"], "why": why})
    json.dump({"added": done, "skipped": skipped}, open("/tmp/add_report.json", "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    print("%d written%s, %d skipped" % (len(done), "" if write else " (dry run)", len(skipped)))
    for s in skipped:
        print("  skipped: %s — %s" % (s["title"], s["why"]))


if __name__ == "__main__":
    main()
