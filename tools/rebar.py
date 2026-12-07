"""Put the bar lines back where the time signature says they go.

Nine of the trumpet arrangements read from sheet music have bars holding more than
their time signature allows - one holds four bars' worth - because bar lines were
missed when the file was written. The notes are in the right order; only the lines
between them are wrong, and a part he reads straight through is unreadable that way.

This takes the part's notes in order and lays them out again in bars of the right
length. A note that would cross a bar line is split in two and tied, the way it would
be written. Nothing else changes: same pitches, same order, same total length.

    python3 rebar.py IN.musicxml OUT.musicxml
"""
import sys, copy
import xml.etree.ElementTree as ET
from fractions import Fraction as F


def measure_len(beats, btype, div):
    return int(F(beats * 4, btype) * div)


def rebar(path, out):
    tree = ET.parse(path)
    root = tree.getroot()
    part = next(root.iter('part'))
    ms = list(part)
    div, beats, btype = 1, 4, 4
    stream, attrs_first, first_implicit = [], None, False
    for mi, m in enumerate(ms):
        a = m.find('attributes')
        if a is not None:
            if a.findtext('divisions'):
                div = int(a.findtext('divisions'))
            t = a.find('time')
            if t is not None and t.findtext('beats'):
                beats = int(t.findtext('beats')); btype = int(t.findtext('beat-type'))
            if attrs_first is None:
                attrs_first = copy.deepcopy(a)
        if mi == 0 and m.get('implicit') == 'yes':
            first_implicit = True
        for n in m.findall('note'):
            stream.append(copy.deepcopy(n))
    full = measure_len(beats, btype, div)

    def dur(n):
        d = n.findtext('duration')
        return int(d) if d else 0

    TYPES = [(4, 'whole'), (2, 'half'), (1, 'quarter'), (F(1, 2), 'eighth'),
             (F(1, 4), '16th'), (F(1, 8), '32nd'), (F(1, 16), '64th')]

    def written(v):
        """The note's written value and dots for a length in divisions, so a piece cut
        at a bar line is still spelled the way it would be engraved."""
        q = F(v, div)
        for base, nm in TYPES:
            if q == base:
                return nm, 0
            if q == base * F(3, 2):
                return nm, 1
            if q == base * F(7, 4):
                return nm, 2
        return None, 0

    def set_dur(n, v):
        """Only a note whose length actually changed loses its written type and dots;
        everything else keeps exactly what the file said."""
        cur = n.find('duration')
        if int(cur.text) == v:
            return
        cur.text = str(v)
        for t in n.findall('type'):
            n.remove(t)
        for d in n.findall('dot'):
            n.remove(d)
        nm, dots = written(v)
        if nm:
            e = ET.Element('type'); e.text = nm
            i = list(n).index(cur) + 1
            n.insert(i, e)
            for k in range(dots):
                n.insert(i + 1 + k, ET.Element('dot'))

    def tie(n, kind):
        for t in n.findall('tie'):
            n.remove(t)
        for t in n.findall('.//tied'):
            pass
        e = ET.SubElement(n, 'tie'); e.set('type', kind)

    bars, cur, used = [], [], 0
    # a pickup keeps the length it had
    first_len = None
    if first_implicit:
        first_len = sum(dur(n) for n in ms[0].findall('note'))
    target = first_len if first_len else full
    for n in stream:
        d = dur(n)
        if d == 0:
            cur.append(n); continue
        while d > 0:
            room = target - used
            if room <= 0:
                bars.append(cur); cur, used = [], 0
                target = full
                room = full
            take = min(room, d)
            piece = copy.deepcopy(n)
            set_dur(piece, take)
            if take < d:
                if piece.find('rest') is None:
                    tie(piece, 'start')
            if d < dur(n) and piece.find('rest') is None:
                tie(piece, 'stop')
            cur.append(piece)
            used += take
            d -= take
    if cur:
        bars.append(cur)

    for m in ms:
        part.remove(m)
    for i, notes in enumerate(bars, 1):
        m = ET.SubElement(part, 'measure')
        m.set('number', str(i))
        if i == 1:
            if first_implicit:
                m.set('implicit', 'yes')
            if attrs_first is not None:
                m.append(attrs_first)
        for n in notes:
            m.append(n)
    tree.write(out, encoding='UTF-8', xml_declaration=True)
    return len(bars), full, div


if __name__ == '__main__':
    n, full, div = rebar(sys.argv[1], sys.argv[2])
    print('%d bars of %d divisions (%d per quarter)' % (n, full, div))
