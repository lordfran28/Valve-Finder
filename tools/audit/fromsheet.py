"""Writes a song file for the site from a published lead sheet: the melody alone, note for note.

build(sheet_path, shift, ...) returns MusicXML text: the sheet's first part, first voice, moved by `shift`
semitones, repeats and endings written out in playing order (or kept, with unfold=False), ties kept,
chord symbols and words left off.
"""
import os, re, sys
from xml.sax.saxutils import escape
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import vfparse

LETTERS = "CDEFGAB"
LOF = {"F": -1, "C": 0, "G": 1, "D": 2, "A": 3, "E": 4, "B": 5}
LOF_STEP = {v: k for k, v in LOF.items()}
KEYS_MAJOR = {-7: "C♭", -6: "G♭", -5: "D♭", -4: "A♭", -3: "E♭", -2: "B♭", -1: "F", 0: "C", 1: "G", 2: "D", 3: "A", 4: "E", 5: "B", 6: "F♯", 7: "C♯"}
KEYS_MINOR = {-7: "A♭", -6: "E♭", -5: "B♭", -4: "F", -3: "C", -2: "G", -1: "D", 0: "A", 1: "E", 2: "B", 3: "F♯", 4: "C♯", 5: "G♯", 6: "D♯", 7: "A♯"}


def key_name(fifths, mode):
    minor = (mode or "major").lower().startswith("min")
    return (KEYS_MINOR if minor else KEYS_MAJOR).get(fifths, "?") + (" minor" if minor else " major")


def fifths_shift(shift, sheet_fifths, want=None):
    """How far along the line of fifths a move of `shift` semitones goes, landing on the key wanted (or the plainest)."""
    d = (shift * 7) % 12
    cands = [d - 12, d, d + 12]
    if want is not None:
        for c in cands:
            if sheet_fifths + c == want:
                return c
    return min(cands, key=lambda c: (abs(sheet_fifths + c) > 6, abs(sheet_fifths + c), abs(c)))


def move(p, shift, df):
    i = LOF[p["step"]] + 7 * p["alter"] + df
    step = LOF_STEP[(i + 1) % 7 - 1]
    alter = (i + 1) // 7
    midi = p["midi"] + shift
    octave = (midi - vfparse.SEMI[step] - alter) // 12 - 1
    return step, alter, octave


def note_xml(n, shift, df, pitch=None):
    out = ["<note>"]
    if n.find("grace") is not None:
        out.append("<grace%s />" % (' slash="yes"' if n.find("grace").get("slash") == "yes" else ""))
    if n.find("rest") is not None:
        out.append("<rest />")
    else:
        step, alter, octave = move(pitch, shift, df)
        out.append("<pitch><step>%s</step>%s<octave>%d</octave></pitch>" % (step, "<alter>%d</alter>" % alter if alter else "", octave))
    d = vfparse.txt(n, "duration")
    if d is not None and n.find("grace") is None:
        out.append("<duration>%s</duration>" % d)
    ties = [t.get("type") for t in n.findall("tie")] if n.find("rest") is None else []
    for t in ties:
        out.append('<tie type="%s" />' % t)
    out.append("<voice>1</voice>")
    ty = vfparse.txt(n, "type")
    if ty:
        out.append("<type>%s</type>" % ty)
    out += ["<dot />"] * len(n.findall("dot"))
    tm = n.find("time-modification")
    if tm is not None and vfparse.txt(tm, "actual-notes") and vfparse.txt(tm, "normal-notes"):
        out.append("<time-modification><actual-notes>%s</actual-notes><normal-notes>%s</normal-notes></time-modification>" % (vfparse.txt(tm, "actual-notes"), vfparse.txt(tm, "normal-notes")))
    if ties:
        out.append("<notations>%s</notations>" % "".join('<tied type="%s" />' % t for t in ties))
    out.append("</note>")
    return "".join(out)


def build(sheet_path, shift, title, composer, tempo=None, want_fifths=None, unfold=True, part_index=0, first=None):
    root = vfparse.xml_root(sheet_path)
    parts = [p for p in root.findall("part") if p.find(".//pitch") is not None]
    part = parts[part_index]
    # read once to know each measure's place in the repeats, with the page's own reader
    names = {}
    parsed = vfparse.read_part(part, "", True)
    els = part.findall("measure")
    order = list(range(len(els)))
    if unfold:
        idx = {id(m): i for i, m in enumerate(parsed["measures"])}
        order = [idx[id(m)] for m in vfparse.unroll(parsed["measures"])]
    sheet_fifths = parsed["key"] if parsed["key"] is not None else 0
    df = fifths_shift(shift, sheet_fifths, want_fifths)
    out = ['<?xml version="1.0" encoding="UTF-8"?>', '<score-partwise version="4.0">',
           "  <work><work-title>%s</work-title></work>" % escape(title),
           "  <identification><creator type=\"composer\">%s</creator><encoding><software>Valve Finder</software></encoding></identification>" % escape(composer or ""),
           '  <part-list><score-part id="P1"><part-name>Trumpet</part-name></score-part></part-list>', '  <part id="P1">']
    # the state of the sheet (divisions, key, time) at each measure, so a bar reached by a repeat still carries the right one
    state, cur = [], {"div": None, "key": (sheet_fifths, parsed["mode"] or "major"), "time": None}
    for m in els:
        for a in m.findall("attributes"):
            if vfparse.txt(a, "divisions"):
                cur["div"] = vfparse.txt(a, "divisions")
            k = a.find("key")
            if k is not None and vfparse.txt(k, "fifths") is not None:
                cur["key"] = (int(vfparse.txt(k, "fifths")), vfparse.txt(k, "mode") or cur["key"][1])
            t = a.find("time")
            if t is not None and vfparse.txt(t, "beats"):
                cur["time"] = (vfparse.txt(t, "beats"), vfparse.txt(t, "beat-type"))
        state.append(dict(cur))
    if first:
        # start at this measure of the sheet (a page that has the chorus without the verse); the voice is read from the top all the same
        order = [i for i in order if i >= first]
    first_voice, last_state, num = None, None, 0
    for m in els:
        n0 = m.find("note")
        if n0 is not None:
            first_voice = vfparse.txt(n0, "voice") or "1"
            break
    # A bar shorter than its time signature is played short by the page only when it says implicit="yes"; otherwise
    # the page fills it with silence. So every short bar that is meant to be short is marked: the pickup, the last
    # bar, a bar cut in two (at a line end, a repeat or an ending), a run of short bars.
    pm = parsed["measures"]
    def short(i):
        return pm[i]["sum"] < pm[i]["want"] - 0.02 and pm[i]["sum"] > 0
    implicit_at = set()
    for pos, i in enumerate(order):
        if not short(i):
            continue
        prev_i = order[pos - 1] if pos else None
        next_i = order[pos + 1] if pos + 1 < len(order) else None
        m = pm[i]
        edge = (pos == 0 or next_i is None or m["repeat_end"] or m["repeat_start"] or
                (next_i is not None and (pm[next_i]["repeat_start"] or pm[next_i]["ending"] != m["ending"])) or
                (prev_i is not None and (pm[prev_i]["repeat_end"] or pm[prev_i]["ending"] != m["ending"])))
        pair = ((next_i is not None and short(next_i)) or (prev_i is not None and short(prev_i)))
        if edge or pair or els[i].get("implicit") == "yes":
            implicit_at.add(i)
    final_key = None
    for pos, i in enumerate(order):
        m = els[i]
        st = state[i]
        num += 1
        implicit = m.get("implicit") == "yes" or i in implicit_at
        out.append('    <measure number="%d"%s>' % (num, ' implicit="yes"' if implicit else ""))
        if last_state is None or any(st[k] != last_state[k] for k in ("div", "key", "time")):
            a = ["<attributes>"]
            if last_state is None or st["div"] != last_state["div"]:
                a.append("<divisions>%s</divisions>" % (st["div"] or "1"))
            if last_state is None or st["key"] != last_state["key"]:
                a.append("<key><fifths>%d</fifths><mode>%s</mode></key>" % (st["key"][0] + df, st["key"][1]))
                if final_key is None:
                    final_key = (st["key"][0] + df, st["key"][1])
            if st["time"] and (last_state is None or st["time"] != last_state["time"]):
                a.append("<time><beats>%s</beats><beat-type>%s</beat-type></time>" % st["time"])
            if last_state is None:
                a.append("<clef><sign>G</sign><line>2</line></clef>")
            a.append("</attributes>")
            out.append("      " + "".join(a))
        if last_state is None and tempo:
            out.append('      <direction placement="above"><direction-type><metronome><beat-unit>quarter</beat-unit><per-minute>%d</per-minute></metronome></direction-type><sound tempo="%d" /></direction>' % (tempo, tempo))
        last_state = st
        if not unfold:
            for b in m.findall("barline"):
                if b.get("location") == "left":
                    out.append("      " + barline_xml(b))
        # time is kept as the sheet writes it: a <backup> steps back, and only the first voice's notes are written,
        # each where it sounds, with a rest wherever that voice is silent
        pending, pend_pitch = None, None
        t, cursor, end = 0.0, 0.0, 0.0

        def flush():
            nonlocal pending, pend_pitch
            if pending is not None:
                out.append("      " + note_xml(pending, shift, df, pend_pitch))
            pending, pend_pitch = None, None

        def rest(d):
            out.append("      <note><rest /><duration>%s</duration><voice>1</voice></note>" % num_text(d))

        for el in m:
            if el.tag == "backup":
                t -= float(vfparse.txt(el, "duration") or 0)
            elif el.tag == "forward":
                t += float(vfparse.txt(el, "duration") or 0)      # counts only if a note follows it
            elif el.tag == "note":
                v = vfparse.txt(el, "voice") or "1"
                grace = el.find("grace") is not None
                d = 0.0 if grace else float(vfparse.txt(el, "duration") or 0)
                if el.find("chord") is not None:
                    if v == first_voice:
                        cp = vfparse.pitch_of(el)
                        if pending is not None and cp and pend_pitch and cp["midi"] > pend_pitch["midi"]:
                            pend_pitch = cp
                    continue
                if v == first_voice:
                    flush()
                    if t - cursor > 1e-6:
                        rest(t - cursor)
                    if el.find("rest") is not None:
                        pending, pend_pitch = el, None
                    else:
                        p = vfparse.pitch_of(el)
                        if p is None:
                            rest(d)
                        else:
                            pending, pend_pitch = el, p
                    cursor = t + d
                t += d
                end = max(end, t)
        flush()
        if end - cursor > 1e-6:
            rest(end - cursor)
        if not unfold:
            for b in m.findall("barline"):
                if b.get("location") != "left":
                    out.append("      " + barline_xml(b))
        elif pos == len(order) - 1:
            out.append('      <barline location="right"><bar-style>light-heavy</bar-style></barline>')
        out.append("    </measure>")
    out += ["  </part>", "</score-partwise>", ""]
    return "\n".join(out), {"fifths": final_key[0] if final_key else df, "mode": final_key[1] if final_key else "major", "bars": num,
                            "time": "%s/%s" % state[0]["time"] if state and state[0]["time"] else None}


def num_text(x):
    return str(int(round(x))) if abs(x - round(x)) < 1e-6 else ("%.4f" % x).rstrip("0")


def barline_xml(b):
    out = ['<barline location="%s">' % (b.get("location") or "right")]
    if vfparse.txt(b, "bar-style"):
        out.append("<bar-style>%s</bar-style>" % vfparse.txt(b, "bar-style"))
    en = b.find("ending")
    if en is not None:
        out.append('<ending number="%s" type="%s" />' % (en.get("number") or "1", en.get("type") or "start"))
    rep = b.find("repeat")
    if rep is not None:
        out.append('<repeat direction="%s"%s />' % (rep.get("direction"), ' times="%s"' % rep.get("times") if rep.get("times") else ""))
    out.append("</barline>")
    return "".join(out)
