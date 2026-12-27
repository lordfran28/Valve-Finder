"""Title matching between the site's song list and a folder of published lead sheets."""
import json, os, re, unicodedata


def fold(t):
    t = unicodedata.normalize("NFD", str(t or ""))
    t = "".join(c for c in t if not unicodedata.combining(c)).lower().replace("&", " and ")
    t = t.replace("’", "'").replace("‘", "'")
    t = re.sub(r"'", "", t)
    return re.sub(r"[^a-z0-9]+", " ", t).strip()


def tune(title):
    """'Body and Soul — Chet Baker (D♭ major)' -> 'body and soul'"""
    t = str(title or "")
    t = re.sub(r"\s*\((?:[A-G][♭♯b#]?\s*(?:major|minor)?|voice|trumpet|intro|backup trumpet|voice and trumpet|take \d+)[^)]*\)\s*$", "", t, flags=re.I)
    t = re.split(r"\s+[—–]\s+", t)[0] if not re.match(r"^[^—–]{2,30}\s[–]\s", t) else t
    t = re.sub(r",?\s+after\s+.+$", "", t, flags=re.I)
    t = re.sub(r"\s*\([^)]*\)\s*$", "", t)
    f = fold(t)
    f = re.sub(r"^(the|a|an) ", "", f)
    return f


# a page's title and the title its sheet goes by, where they differ
ALIASES = {"c c rider": ["see see rider", "see see rider blues"], "my bonnie lies over the ocean": ["my bonnie"],
           "struttin with some barbeque": ["struttin with some barbecue"], "peanut vendor": ["peanut vendor the el manisero"],
           "shchedryk": ["carol of the bells"], "moonlight on the ganges": ["jenseits des ganges"],
           "dixie": ["i wish i was in dixies land"], "black and blue": ["what did i do to be so black and blue"],
           "trouble in mind": ["trouble in mind blues"], "man on the flying trapeze": ["daring young man on the flying trapeze"]}


def site_songs(index="songs/index.json"):
    out = []
    for s in json.load(open(index, encoding="utf-8"))["songs"]:
        if s.get("removed"):
            continue
        out.append(s)
    return out


def ewld_sheets(root="/tmp/ewld"):
    import sqlite3
    c = sqlite3.connect(os.path.join(root, "OpenEWLD.db"))
    rows = c.execute("select w.id, w.title, w.first_performance_date, w.path_leadsheet from works w").fetchall()
    out, seen = [], set()
    for wid, title, year, path in rows:
        if path in seen:
            continue
        seen.add(path)
        authors = [dict(name=r[0], birth=r[1], death=r[2]) for r in c.execute(
            "select a.common_name, a.birth, a.death from work_author wa join authors a on a.common_name = wa.author where wa.id = ?", (wid,))]
        p = os.path.join(root, path)
        if os.path.exists(p):
            out.append({"id": wid, "title": title, "year": year, "path": p, "authors": authors, "tune": tune(title)})
    return out


def wikifonia_sheets(root="/tmp/src/wikifonia/Wikifonia"):
    """The old Wikifonia collection: files named 'Composer, Lyricist - Title.mxl' (later versions end .mxl.1, .mxl.2)."""
    out = []
    if not os.path.isdir(root):
        return out
    for name in sorted(os.listdir(root)):
        m = re.match(r"^(.*?) - (.+?)\.mxl(\.\d+)?$", name)
        if not m or name.startswith("."):
            continue
        out.append({"id": name, "title": m.group(2).strip(), "year": None, "path": os.path.join(root, name),
                    "authors": [{"name": a.strip()} for a in m.group(1).split(",")], "tune": tune(m.group(2)), "source": "Wikifonia"})
    return out


def sheets():
    e = ewld_sheets()
    for x in e:
        x["source"] = "OpenEWLD"
    return e + wikifonia_sheets()
