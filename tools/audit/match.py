#!/usr/bin/env python3
"""Sets each open song beside the published lead sheet of the same title and says how far apart they are.

    python3 tools/audit/match.py [--show "Title words"] [--json out.json]

The lead sheets are OpenEWLD (public-domain sheets, cloned to /tmp/ewld) and the old Wikifonia collection
(unpacked in /tmp/src/wikifonia), which is read only to check a melody: nothing is copied from it onto the site
unless the tune is in the public domain.
"""
import collections, json, os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import titles, vfparse, compare


def pair(site_file, sheet_path):
    a, b = vfparse.read(site_file), vfparse.read(sheet_path, True)
    side = {}
    if os.path.exists(site_file + ".vf.json"):
        side = json.load(open(site_file + ".vf.json", encoding="utf-8"))
    pa = a["parts"][min((side.get("settings") or {}).get("part") or 0, len(a["parts"]) - 1)]
    pb = b["parts"][0]
    best = None
    for ua in (True, False):
        for ub in (True, False):
            la, lb = vfparse.line(pa, ua), vfparse.line(pb, ub)
            r, k = compare.best_shift(compare.pcs(la), compare.pcs(lb))
            if best is None or r > best["ratio"] + 1e-9:
                best = {"ratio": r, "shift": k, "ua": ua, "ub": ub, "la": la, "lb": lb}
    best.update(pa=pa, pb=pb, side=side, a=a, b=b)
    return best


def bar_of(part, unfold, t):
    t0 = 0.0
    for m in (vfparse.unroll(part["measures"]) if unfold else part["measures"]):
        if t < t0 + m["len"] - 1e-6:
            return m["number"]
        t0 += m["len"]
    return "?"


def differences(p):
    out = []
    la, lb, k = p["la"], p["lb"], p["shift"]
    for tag, i1, i2, j1, j2 in compare.opcodes(compare.pcs(la), compare.pcs(lb), k):
        if tag == "equal":
            continue
        out.append({"site_bar": bar_of(p["pa"], p["ua"], la[i1][0]) if i1 < len(la) else "end",
                    "sheet_bar": bar_of(p["pb"], p["ub"], lb[j1][0]) if j1 < len(lb) else "end",
                    "site": [vfparse.name(n[2]) for n in la[i1:i2]], "sheet": [vfparse.name(n[2] + k) for n in lb[j1:j2]]})
    return out


def collapsed(seq):
    out = []
    for x in seq:
        if not out or out[-1] != x:
            out.append(x)
    return out


def same_tune(p):
    """Agreement once repeated notes are folded together: what is left when dropped ties are set aside."""
    import difflib
    a = collapsed(compare.pcs(p["la"]))
    b = collapsed([x + p["shift"] for x in compare.pcs(p["lb"])])
    return difflib.SequenceMatcher(None, a, b, autojunk=False).ratio()


def rhythm_agreement(p):
    """Of the notes both have, the share whose lengths agree (after scaling one to the other's beat)."""
    la, lb, k = p["la"], p["lb"], p["shift"]
    pairs = []
    for tag, i1, i2, j1, j2 in compare.opcodes(compare.pcs(la), compare.pcs(lb), k):
        if tag == "equal":
            pairs += [(la[i1 + x], lb[j1 + x]) for x in range(i2 - i1)]
    if len(pairs) < 4:
        return 0.0, 1.0
    best = (0.0, 1.0)
    for scale in (1.0, 2.0, 0.5):
        ok = 0
        for (x, y), (x2, y2) in zip(pairs, pairs[1:]):
            if abs((x2[0] - x[0]) - (y2[0] - y[0]) * scale) < 0.13:
                ok += 1
        r = ok / (len(pairs) - 1)
        if r > best[0]:
            best = (r, scale)
    return best


SKIP = ("arban", "clarke", "warmup")


def candidates():
    """Each open song with every published sheet of the same title."""
    S, E = titles.site_songs(), titles.sheets()
    by = collections.defaultdict(list)
    for e in E:
        by[e["tune"]].append(e)
    for s in S:
        if s.get("locked") or s.get("category") in SKIP:
            continue
        yield s, by.get(titles.tune(s["title"]), [])


def best_pair(s, sheets):
    best, be = None, None
    for e in sheets:
        try:
            p = pair(s["file"], e["path"])
        except Exception:
            continue
        # the Wikifonia file wins a tie: OpenEWLD is the same sheet after a program took its empty bars out
        score = p["ratio"] + (0.0005 if e["source"] == "Wikifonia" else 0)
        if best is None or score > best[0]:
            best, be = (score, p), e
    return (best[1], be) if best else (None, None)


def main():
    show = sys.argv[sys.argv.index("--show") + 1].lower() if "--show" in sys.argv else None
    rows = []
    none = []
    for s, sh in candidates():
        if show and show not in s["title"].lower():
            continue
        p, e = best_pair(s, sh)
        if p is None:
            none.append(s["file"])
            continue
        d = differences(p)
        rh, scale = rhythm_agreement(p)
        rows.append({"file": s["file"], "sheet": e["path"], "year": e["year"], "source": e["source"], "category": s.get("category"), "sheets": len(sh), "ratio": round(p["ratio"], 3), "shift": p["shift"],
                     "site_notes": len(p["la"]), "sheet_notes": len(p["lb"]), "rhythm": round(rh, 3), "scale": scale,
                     "unfold": [p["ua"], p["ub"]], "folded": round(same_tune(p), 3), "differences": d, "checked": p["side"].get("checked")})
    rows.sort(key=lambda r: r["ratio"])
    for r in rows:
        print("%.3f rhythm %.2f  %s  (%d notes, sheet %d, shift %+d)" % (r["ratio"], r["rhythm"], r["file"][6:], r["site_notes"], r["sheet_notes"], r["shift"]))
        if show:
            for d in r["differences"]:
                print("     bar %s (sheet bar %s): %s  /  sheet %s" % (d["site_bar"], d["sheet_bar"], " ".join(d["site"]) or "-", " ".join(d["sheet"]) or "-"))
    print("%d open songs with no published sheet of the same title" % len(none))
    if "--json" in sys.argv:
        json.dump({"pairs": rows, "none": none}, open(sys.argv[sys.argv.index("--json") + 1], "w", encoding="utf-8"), ensure_ascii=False, indent=1)


if __name__ == "__main__":
    main()
