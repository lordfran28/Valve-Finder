#!/usr/bin/env python3
"""Checks each art song's sung line against the OpenScore Lieder score it came from.

    python3 tools/audit/artsongs.py /tmp/src/lieder [--json out.json]

The score is found by its melody, not its title: the song's first notes are looked for among the voice parts of
the whole corpus. Then every note is compared, in order.
"""
import collections, difflib, glob, json, os, pickle, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import vfparse


def seq(path, strict=False):
    s = vfparse.read(path, strict)
    if not s["parts"]:
        return []
    return [n[2] + s["parts"][0]["transpose"] * 0 for n in vfparse.line(s["parts"][0], False)]


def grams(sq, n=8):
    return {tuple(sq[i:i + n]) for i in range(0, max(0, len(sq) - n + 1))}


def main():
    root = sys.argv[1]
    cache = "/tmp/lieder_seqs.pickle"
    if os.path.exists(cache):
        corpus = pickle.load(open(cache, "rb"))
    else:
        corpus = {}
        for f in glob.glob(os.path.join(root, "scores", "*", "*", "*", "*.mxl")):
            try:
                corpus[f] = seq(f, True)
            except Exception:
                pass
        pickle.dump(corpus, open(cache, "wb"))
    index = collections.defaultdict(set)
    for f, sq in corpus.items():
        for g in grams(sq):
            index[g].add(f)
    rows = []
    for f in sorted(glob.glob("songs/Art songs/*.musicxml")):
        a = seq(f)
        votes = collections.Counter()
        for g in grams(a):
            for src in index.get(g, ()):
                votes[src] += 1
        if not votes:
            rows.append({"file": f, "source": None, "ratio": 0})
            continue
        best = None
        for src, _ in votes.most_common(3):
            r = difflib.SequenceMatcher(None, a, corpus[src], autojunk=False)
            ratio = r.ratio()
            if best is None or ratio > best[0]:
                best = (ratio, src, r.get_opcodes())
        diffs = [(t, [vfparse.name(x) for x in a[i1:i2]], [vfparse.name(x) for x in corpus[best[1]][j1:j2]]) for t, i1, i2, j1, j2 in best[2] if t != "equal"]
        rows.append({"file": f, "source": best[1][len(root) + 1:], "ratio": round(best[0], 4), "notes": len(a), "source_notes": len(corpus[best[1]]), "differences": diffs})
    same = sum(1 for r in rows if r["ratio"] == 1)
    print("%d art songs, %d the same as their score note for note" % (len(rows), same))
    for r in rows:
        if r["ratio"] < 1:
            print("%.3f %s  <- %s  (%s notes, score %s)" % (r["ratio"], r["file"][16:], r["source"], r.get("notes"), r.get("source_notes")))
            for t, x, y in r.get("differences", [])[:6]:
                print("      %s: %s / score %s" % (t, " ".join(x[:12]) or "-", " ".join(y[:12]) or "-"))
    if "--json" in sys.argv:
        json.dump(rows, open(sys.argv[sys.argv.index("--json") + 1], "w", encoding="utf-8"), ensure_ascii=False, indent=1)


if __name__ == "__main__":
    main()
