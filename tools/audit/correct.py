#!/usr/bin/env python3
"""Sets each open tune beside its published lead sheet and, where the page departs from it, writes the sheet's
melody in the page's own key and octave.

    python3 tools/audit/correct.py            what would change
    python3 tools/audit/correct.py --write    change the files and their .vf.json

Only songs marked unchecked (written without a sheet) are touched. A song whose notes and rhythm already agree
with the sheet keeps its file and loses the "unconfirmed" mark. A song that has music the sheet doesn't have,
or that agrees with no sheet closely, is left alone and listed.
"""
import collections, datetime, json, os, re, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import titles, vfparse, compare, match, fromsheet

TODAY = "26 December 2026"
REPORT = "/tmp/correct_report.json"


def played(part):
    return [(round(n[0], 3), n[2]) for n in vfparse.line(part, True)]


def fold_line(line):
    out = []
    for n in line:
        if not out or out[-1][2] != n[2]:
            out.append(n)
    return out


def span(p):
    """The stretch of the sheet the page covers: (first measure, last measure) by index, and how much of each side is missing."""
    # repeated notes are folded together first, so a held note struck again doesn't count as music of the page's own
    la, lb, k = fold_line(p["la"]), fold_line(p["lb"]), p["shift"]
    ops = compare.opcodes(compare.pcs(la), compare.pcs(lb), k)
    eq = [o for o in ops if o[0] == "equal"]
    if not eq:
        return None
    lead_sheet = eq[0][3]
    lead_site = eq[0][1]
    tail_sheet = len(lb) - eq[-1][4]
    tail_site = len(la) - eq[-1][2]
    inner_site = inner_sheet = 0
    longest_site_only = max([i2 - i1 - (j2 - j1) for t, i1, i2, j1, j2 in ops if t != "equal"] or [0])
    cover = sum(i2 - i1 for t, i1, i2, j1, j2 in ops if t == "equal") / max(1, len(la))
    first_t = lb[eq[0][3]][0]
    return {"lead_sheet": lead_sheet, "lead_site": lead_site, "tail_sheet": tail_sheet, "tail_site": tail_site,
            "cover": cover, "first_t": first_t, "longest_site_only": longest_site_only}


def measure_index(part, unfold, t):
    """Index (in the file) of the measure sounding at time t of the line."""
    t0 = 0.0
    ms = part["measures"]
    seq = vfparse.unroll(ms) if unfold else ms
    pos = {id(m): i for i, m in enumerate(ms)}
    for m in seq:
        if t < t0 + m["len"] - 1e-6:
            return pos[id(m)]
        t0 += m["len"]
    return len(ms) - 1


def facts_dict(side):
    return collections.OrderedDict((f[0], f[1]) for f in (side.get("details") or {}).get("facts", []) if isinstance(f, list) and len(f) == 2)


def strip_trumpet(text):
    return re.sub(r"\s*\([^()]*for the trumpet\)", "", text or "")


def new_side(side, info, lo, hi, source, rebuilt, partial):
    side = json.loads(json.dumps(side))
    d = side.setdefault("details", {})
    title = d.get("title") or side.get("title")
    f = facts_dict(side)
    key = fromsheet.key_name(info["fifths"], info["mode"])
    src = "Lead sheet from the Wikifonia collection" + ("; also in OpenEWLD, the public-domain lead sheets" if source == "OpenEWLD" or source == "both" else "")
    out = []
    if "Song" in f:
        out.append(["Song", f["Song"]])
    if rebuilt:
        d["lead"] = "%s, the tune as the published lead sheet has it: the melody alone, in %s, concert %s to %s. Held notes are tied and the repeats stand as printed." % (title, key, lo, hi)
        out.append(["Melody", "The published lead sheet, note for note; the words and chords are left off" + ("; the chorus alone, as before" if partial else "")])
        out.append(["Key", key + " concert"])
        out.append(["Range", "%s to %s concert" % (lo, hi)])
        if info.get("time"):
            out.append(["Meter", info["time"]])
        if "Tempo" in f:
            out.append(["Tempo", f["Tempo"]])
        out.append(["Bars", "%d as printed" % info["bars"]])
        out.append(["Source", src])
        out.append(["Checked", "%s, against the lead sheet. The page had struck held notes again or strayed from the printed line; it now follows the sheet." % TODAY])
        side["units"] = {"count": info["bars"], "unit": "Bar"}
    else:
        lead = strip_trumpet(d.get("lead") or "")
        lead = re.sub(r"\s*Not read from a sheet:[^.]*\.", "", lead).strip()
        d["lead"] = lead
        for k, v in f.items():
            if k in ("Song", "Line", "Source"):
                continue
            out.append([k, strip_trumpet(v)])
        out.append(["Source", src])
        out.append(["Checked", "%s: the notes and their rhythm agree with the lead sheet." % TODAY])
    d["facts"] = out
    side["checked"] = True
    side["updatedAt"] = datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.000Z")
    return side


def decide(s, sheets):
    """Returns (action, reason, payload)."""
    p, e = match.best_pair(s, sheets)
    if p is None:
        return "none", "no sheet of this title could be read", None
    folded = match.same_tune(p)
    sp = span(p)
    row = {"file": s["file"], "sheet": e["path"], "source": e["source"], "ratio": round(p["ratio"], 3), "folded": round(folded, 3), "shift": p["shift"]}
    if sp is None or p["ratio"] < 0.5:
        return "leave", "the sheet of this title is another tune or another setting (agreement %.2f)" % p["ratio"], row
    first, last = None, None
    partial = False
    # the page has only part of the sheet (the chorus without the verse): keep to that part
    if sp["lead_sheet"] >= 8 and sp["lead_site"] <= 2:
        first = measure_index(p["pb"], p["ub"], sp["first_t"])
        partial = True
    if sp["longest_site_only"] >= 8 or sp["lead_site"] >= 8 or sp["tail_site"] >= 8:
        return "leave", "the page has a stretch of music the sheet doesn't have", row
    cover = sp["cover"]
    if cover < 0.85:
        return "leave", "only %d%% of the page's notes are in the sheet" % round(cover * 100), row
    row.update(first=first, partial=partial, pair=p, sheet_entry=e)
    return "build", "", row


def main():
    write = "--write" in sys.argv
    only = sys.argv[sys.argv.index("--only") + 1].lower() if "--only" in sys.argv else None
    all_sheets = titles.sheets()
    by = collections.defaultdict(list)
    for e in all_sheets:
        by[e["tune"]].append(e)
    ewld_tunes = {e["tune"] for e in all_sheets if e["source"] == "OpenEWLD"}
    report = []
    for s in titles.site_songs():
        if s.get("locked") or s.get("category") != "arrangements" or not s.get("unchecked"):
            continue
        if only and only not in s["title"].lower():
            continue
        tune = titles.tune(s["title"])
        sheets = by.get(tune, []) + [e for a in titles.ALIASES.get(tune, []) for e in by.get(a, [])]
        if not sheets:
            report.append({"file": s["file"], "action": "none", "reason": "no published sheet of this title"})
            continue
        action, reason, row = decide(s, sheets)
        if action != "build":
            report.append({"file": s["file"], "action": action, "reason": reason, **{k: v for k, v in (row or {}).items() if k in ("sheet", "ratio", "folded")}})
            continue
        p, e = row.pop("pair"), row.pop("sheet_entry")
        side = p["side"]
        tempo = (side.get("settings") or {}).get("tempo") or p["pa"]["tempo"] or 120
        composer = facts_dict(side).get("Song") or p["a"]["composer"]
        try:
            xml, info = fromsheet.build(e["path"], p["shift"], side.get("title") or s["title"], composer, tempo=tempo,
                                        want_fifths=p["pa"]["key"], unfold=False, first=row["first"])
        except Exception as x:
            report.append({"file": s["file"], "action": "leave", "reason": "the sheet could not be written out: %s" % x})
            continue
        tmp = "/tmp/_built.musicxml"
        open(tmp, "w", encoding="utf-8").write(xml)
        new = vfparse.read(tmp)["parts"][0]
        bad = [m["number"] for i, m in enumerate(new["measures"]) if not m["implicit"] and abs(m["sum"] - m["want"]) > 0.02 and not (i in (0, len(new["measures"]) - 1) and m["sum"] < m["want"])]
        line_new = vfparse.line(new, True)
        if not line_new:
            report.append({"file": s["file"], "action": "leave", "reason": "the sheet came out empty"})
            continue
        lo, hi = min(n[2] for n in line_new), max(n[2] for n in line_new)
        same = played(new) == played(p["pa"])
        import difflib
        fa = [n[2] for n in fold_line(vfparse.line(p["pa"], True))]
        best_fit, changed = 0.0, []
        for unf in (True, False):
            fb = [n[2] for n in fold_line(vfparse.line(new, unf))]
            sm = difflib.SequenceMatcher(None, fa, fb, autojunk=False)
            if sm.ratio() > best_fit:
                best_fit = sm.ratio()
                changed = ["%s -> %s" % (" ".join(vfparse.name(x) for x in fa[i1:i2]) or "nothing", " ".join(vfparse.name(x) for x in fb[j1:j2]) or "nothing")
                           for t, i1, i2, j1, j2 in sm.get_opcodes() if t != "equal" and max(i2 - i1, j2 - j1) <= 6]
        if best_fit < 0.8:
            report.append({"file": s["file"], "action": "leave", "reason": "not sure: the page and the sheet agree on %d%% of the line only" % round(best_fit * 100), "sheet": e["path"], "ratio": row["ratio"]})
            continue
        src = "both" if (tune in ewld_tunes) else e["source"]
        if len(bad) > 2:
            report.append({"file": s["file"], "action": "leave", "reason": "the sheet itself has bars that don't add up (%s)" % ", ".join(bad[:6]), "sheet": e["path"]})
            continue
        old_line = vfparse.line(p["pa"], True)
        olo, ohi = min(n[2] for n in old_line), max(n[2] for n in old_line)
        if (lo < 52 and lo < olo - 2) or (hi > 86 and hi > ohi + 2):
            report.append({"file": s["file"], "action": "leave", "reason": "the sheet in this key runs %s to %s" % (vfparse.name(lo), vfparse.name(hi)), "sheet": e["path"]})
            continue
        entry = {"file": s["file"], "action": "confirm" if same else "rebuild", "sheet": e["path"], "source": src, "ratio": row["ratio"], "folded": row["folded"],
                 "shift": p["shift"], "old_notes": len(vfparse.line(p["pa"], True)), "new_notes": len(line_new), "bars": info["bars"], "bad_bars": bad,
                 "partial": row["partial"], "fit": round(best_fit, 3), "changed": changed, "range": [vfparse.name(lo), vfparse.name(hi)], "old_range": [vfparse.name(olo), vfparse.name(ohi)], "key": fromsheet.key_name(info["fifths"], info["mode"])}
        report.append(entry)
        if write:
            ns = new_side(side, info, vfparse.name(lo), vfparse.name(hi), src, not same, row["partial"])
            if not same:
                open(s["file"], "w", encoding="utf-8").write(xml)
            json.dump(ns, open(s["file"] + ".vf.json", "w", encoding="utf-8"), ensure_ascii=False)
    json.dump(report, open(REPORT, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    c = collections.Counter(r["action"] for r in report)
    print(dict(c))
    for r in report:
        if r["action"] in ("leave", "none"):
            print("  left alone: %s — %s" % (r["file"][6:], r["reason"]))


if __name__ == "__main__":
    main()
