"""How closely two melodies agree, whatever key or octave each is in."""
import difflib


def pcs(line):
    return [n[2] for n in line]


def best_shift(a, b):
    """The transposition of b (in semitones) under which its notes line up best with a; returns (ratio, shift)."""
    if not a or not b:
        return 0.0, 0
    best = (0.0, 0)
    ma, mb = sorted(a)[len(a) // 2], sorted(b)[len(b) // 2]
    base = ma - mb
    for k in range(base - 9, base + 10):
        sm = difflib.SequenceMatcher(None, a, [x + k for x in b], autojunk=False)
        r = sm.ratio()
        if r > best[0]:
            best = (r, k)
    return best


def opcodes(a, b, k):
    return difflib.SequenceMatcher(None, a, [x + k for x in b], autojunk=False).get_opcodes()


def merged(line):
    """Repeated notes of one pitch joined: a sheet may split a note the other holds."""
    out = []
    for n in line:
        if out and out[-1][2] == n[2] and abs(out[-1][0] + out[-1][1] - n[0]) < 0.01:
            out[-1] = (out[-1][0], out[-1][1] + n[1], n[2])
        else:
            out.append(n)
    return out
