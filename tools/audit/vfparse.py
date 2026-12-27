"""Reads a song file the way the page does: first voice, top note of a chord, ties joined.

read(path) -> {title, parts:[{name, key, mode, time, tempo, transpose, measures:[{number, len, want, implicit,
notes:[{t, dur, midi, grace, tied}]}]}]}   (times and lengths in quarter notes, pitches as written)
"""
import io, os, re, zipfile
import xml.etree.ElementTree as ET

SEMI = {"C": 0, "D": 2, "E": 4, "F": 5, "G": 7, "A": 9, "B": 11}


def xml_root(path):
    data = open(path, "rb").read()
    if data[:2] == b"PK":
        z = zipfile.ZipFile(io.BytesIO(data))
        name = None
        try:
            c = ET.fromstring(z.read("META-INF/container.xml"))
            for el in c.iter():
                if el.tag.endswith("rootfile"):
                    name = el.get("full-path")
                    break
        except (KeyError, ET.ParseError):
            pass
        if not name:
            name = [n for n in z.namelist() if n.lower().endswith((".xml", ".musicxml")) and not n.startswith("META-INF")][0]
        data = z.read(name)
    return ET.fromstring(data)


def txt(el, tag):
    k = el.find(tag)
    return k.text.strip() if k is not None and k.text else None


def pitch_of(n):
    p = n.find("pitch")
    if p is None:
        return None
    step, octv = txt(p, "step"), txt(p, "octave")
    if step not in SEMI or octv is None:
        return None
    alter = int(round(float(txt(p, "alter") or 0)))
    return {"step": step, "alter": alter, "octave": int(octv), "midi": 12 * (int(octv) + 1) + SEMI[step] + alter}


def read_part(part, name, strict=False):
    """strict: time is kept as written (a <backup> steps back, every <forward> counts), which the page does not do."""
    div, tempo, first_voice, time_len, held = 1.0, None, None, 4.0, None
    key, mode, time, transpose = None, None, None, None
    measures, cur_ending = [], None
    for m in part.findall("measure"):
        meas = {"number": m.get("number") or str(len(measures) + 1), "notes": [], "implicit": m.get("implicit") == "yes",
                "repeat_start": False, "repeat_end": 0, "ending": None, "rests": 0.0}
        t, last, ending_stops, t_end = 0.0, None, False, 0.0
        for el in m:
            n = el.tag
            if n == "attributes":
                d = txt(el, "divisions")
                if d and float(d) > 0:
                    div = float(d)
                tm = el.find("time")
                if tm is not None:
                    b, bt = txt(tm, "beats"), txt(tm, "beat-type")
                    try:
                        time_len = float(b) * 4 / float(bt)
                        if time is None:
                            time = "%s/%s" % (b, bt)
                        meas["time"] = "%s/%s" % (b, bt)
                    except (TypeError, ValueError):
                        pass
                k = el.find("key")
                if k is not None and txt(k, "fifths") is not None:
                    if key is None:
                        key, mode = int(txt(k, "fifths")), txt(k, "mode") or "major"
                    meas["key"] = int(txt(k, "fifths"))
                tr = el.find("transpose")
                if tr is not None and transpose is None:
                    transpose = int(txt(tr, "chromatic") or 0) + 12 * int(txt(tr, "octave-change") or 0)
            elif n in ("direction", "sound"):
                s = el if n == "sound" else el.find("sound")
                if s is not None and s.get("tempo") and tempo is None:
                    try:
                        tempo = round(float(s.get("tempo")))
                    except ValueError:
                        pass
            elif n == "barline":
                rep = el.find("repeat")
                if rep is not None:
                    if rep.get("direction") == "forward":
                        meas["repeat_start"] = True
                    else:
                        try:
                            meas["repeat_end"] = int(rep.get("times") or 2) or 2
                        except ValueError:
                            meas["repeat_end"] = 2
                en = el.find("ending")
                if en is not None:
                    if en.get("type") == "start":
                        nums = [int(x) for x in re.findall(r"\d+", en.get("number") or "")]
                        cur_ending = nums or None
                    else:
                        ending_stops = True
            elif n == "backup" and strict:
                t -= float(txt(el, "duration") or 0) / div
            elif n == "forward":
                fv = txt(el, "voice")
                if strict or fv is None or first_voice is None or fv == first_voice:
                    t += float(txt(el, "duration") or 0) / div
            elif n == "note":
                v = txt(el, "voice") or "1"
                if first_voice is None:
                    first_voice = v
                if v != first_voice:
                    if strict and el.find("chord") is None and el.find("grace") is None:
                        t += float(txt(el, "duration") or 0) / div
                        t_end = max(t_end, t)
                    continue
                grace = el.find("grace") is not None
                chord = el.find("chord") is not None
                rest = el.find("rest") is not None
                dur = 0.0 if grace else float(txt(el, "duration") or 0) / div
                if chord:
                    if last is not None and not rest:
                        cp = pitch_of(el)
                        if cp and cp["midi"] > last["midi"]:
                            last.update(cp)
                    continue
                if rest:
                    t += dur
                    t_end = max(t_end, t)
                    meas["rests"] += dur
                    last = held = None
                    continue
                p = pitch_of(el)
                if not p:
                    t += dur
                    last = None
                    continue
                ties = [x.get("type") for x in el.findall("tie")]
                note = dict(p, t=t, dur=dur, grace=grace, tied=("stop" in ties and held is not None))
                meas["notes"].append(note)
                last = note
                held = note if "start" in ties else None
                t += dur
                t_end = max(t_end, t)
        meas["ending"] = cur_ending
        if ending_stops:
            cur_ending = None
        if strict:
            t = t_end          # where the last note ends: a <forward> with nothing after it adds no length
        meas["sum"] = t
        meas["want"] = time_len
        meas["len"] = t if meas["implicit"] else max(t, time_len)
        measures.append(meas)
    return {"name": name, "measures": measures, "key": key, "mode": mode, "time": time, "tempo": tempo, "transpose": transpose or 0}


def read_xml(path, strict=False):
    root = xml_root(path)
    if root.tag != "score-partwise":
        raise ValueError("not partwise MusicXML: " + root.tag)
    names = {sp.get("id"): (txt(sp, "part-name") or "") for sp in root.iter("score-part")}
    wt = root.find("work/work-title")
    mt = root.find("movement-title")
    title = ((wt.text if wt is not None else None) or (mt.text if mt is not None else None) or "").strip()
    composer = ", ".join(c.text.strip() for c in root.iter("creator") if c.text and c.get("type") in (None, "composer"))
    all_parts = [read_part(p, names.get(p.get("id")) or "Part", strict) for p in root.findall("part")]
    parts = [p for p in all_parts if any(m["notes"] for m in p["measures"])]
    return {"title": title, "composer": composer, "parts": parts, "empty_parts": len(all_parts) - len(parts), "kind": "xml"}


def read_midi(path):
    import mido
    mid = mido.MidiFile(path)
    tpq = mid.ticks_per_beat
    parts, tempo, num, den, key, midi_mode = [], None, 4, 4, None, None
    for tr in mid.tracks:
        for msg in tr:
            if msg.type == "set_tempo" and tempo is None:
                tempo = round(mido.tempo2bpm(msg.tempo))
            elif msg.type == "time_signature" and (num, den) == (4, 4):
                num, den = msg.numerator, msg.denominator
            elif msg.type == "key_signature" and key is None:
                k = msg.key
                minor = k.endswith("m")
                order = ["Cb", "Gb", "Db", "Ab", "Eb", "Bb", "F", "C", "G", "D", "A", "E", "B", "F#", "C#", "G#", "D#", "A#"]
                if k.rstrip("m") in order:
                    key = order.index(k.rstrip("m")) - 7 - (3 if minor else 0)
                    midi_mode = "minor" if minor else "major"
    bar = num * 4.0 / den
    for tr in mid.tracks:
        t, on, notes = 0, {}, []
        for msg in tr:
            t += msg.time
            if msg.type == "note_on" and msg.velocity > 0:
                on.setdefault(msg.note, []).append(t)
            elif msg.type in ("note_off", "note_on") and on.get(getattr(msg, "note", -1)):
                s = on[msg.note].pop(0)
                notes.append({"t": s / tpq, "dur": (t - s) / tpq, "midi": msg.note, "grace": False, "tied": False})
        if not notes:
            continue
        notes.sort(key=lambda n: (n["t"], -n["midi"]))
        # top note where several start together
        top = []
        for n in notes:
            if top and abs(top[-1]["t"] - n["t"]) < 0.03:
                continue
            top.append(n)
        nb = int(max(n["t"] for n in top) // bar) + 1
        measures = [{"number": str(i + 1), "notes": [], "implicit": False, "sum": bar, "want": bar, "len": bar, "rests": 0.0,
                     "repeat_start": False, "repeat_end": False, "ending": None} for i in range(nb)]
        for n in top:
            b = int(n["t"] // bar)
            measures[b]["notes"].append(dict(n, t=n["t"] - b * bar))
        parts.append({"name": tr.name or "Track", "measures": measures, "key": key, "mode": midi_mode, "time": "%d/%d" % (num, den),
                      "tempo": tempo, "transpose": 0, "poly": len(notes) - len(top)})
    return {"title": "", "composer": "", "parts": parts, "empty_parts": 0, "kind": "midi"}


def read(path, strict=False):
    low = path.lower()
    if low.endswith((".mid", ".midi")):
        return read_midi(path)
    return read_xml(path, strict)


def unroll(ms):
    """Repeats and endings written out in playing order, as the page plays them."""
    out, start, pas, i, guard = [], 0, 1, 0, 0
    while i < len(ms):
        guard += 1
        if guard > len(ms) * 12 + 50:
            return list(ms)
        m = ms[i]
        if i != start:
            if m["repeat_start"]:
                start, pas = i, 1
            elif not m["ending"] and i > 0 and ms[i - 1]["ending"]:
                start, pas = i, 1
        if m["ending"] and pas not in m["ending"]:
            i += 1
            continue
        out.append(m)
        if m["repeat_end"]:
            if pas < m["repeat_end"]:
                pas += 1
                i = start
                continue
            if not m["ending"]:
                start, pas = i + 1, 1
        i += 1
    return out


def line(part, unfold=False):
    """The melody as [(onset, length, midi)] in quarters from the start, ties joined, graces left out."""
    out, t0, held = [], 0.0, None
    for m in (unroll(part["measures"]) if unfold else part["measures"]):
        for n in m["notes"]:
            if n["grace"]:
                continue
            if n["tied"] and out and out[-1][2] == n["midi"]:
                out[-1] = (out[-1][0], out[-1][1] + n["dur"], out[-1][2])
                continue
            out.append((t0 + n["t"], n["dur"], n["midi"]))
        t0 += m["len"]
    return out


NAMES = ["C", "D♭", "D", "E♭", "E", "F", "F♯", "G", "A♭", "A", "B♭", "B"]


def name(midi):
    return "%s%d" % (NAMES[midi % 12], midi // 12 - 1)
