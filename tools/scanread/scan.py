"""Read noteheads off an engraved-but-scanned score by image analysis.

By-eye reading of scans produced wrong notes on every song checked, so this
measures instead of guessing: fit the staff lines, erase them, fill the hollow
noteheads, open with an ellipse the size of a notehead, and report every blob
that survives with its pitch (staff step) and its x.
"""
import numpy as np, cv2, fitz, math


# ---------- page ----------

def page_img(pdf, pageno, dpi=300):
    doc = fitz.open(pdf)
    p = doc[pageno]
    pix = p.get_pixmap(dpi=dpi)
    img = np.frombuffer(pix.samples, dtype=np.uint8).reshape(pix.h, pix.w, pix.n)
    g = cv2.cvtColor(img[:, :, :3], cv2.COLOR_RGB2GRAY) if pix.n >= 3 else img[:, :, 0]
    return g


def binar(g):
    _, b = cv2.threshold(g, 0, 255, cv2.THRESH_BINARY_INV + cv2.THRESH_OTSU)
    return b                      # ink = 255


def deskew(b, span=2.0, step=0.1):
    """Rotate so the staff lines are level: maximise the variance of the row ink profile."""
    h, w = b.shape
    best, bang = -1, 0.0
    a = -span
    while a <= span + 1e-9:
        M = cv2.getRotationMatrix2D((w / 2, h / 2), a, 1.0)
        r = cv2.warpAffine(b, M, (w, h), flags=cv2.INTER_NEAREST, borderValue=0)
        pr = r.sum(axis=1).astype(np.float64)
        v = pr.var()
        if v > best:
            best, bang = v, a
        a += step
    if abs(bang) < 1e-9:
        return b, 0.0
    M = cv2.getRotationMatrix2D((w / 2, h / 2), bang, 1.0)
    return cv2.warpAffine(b, M, (w, h), flags=cv2.INTER_NEAREST, borderValue=0), bang


# ---------- staves ----------

def line_rows(b, frac=0.35):
    """Rows that look like staff lines: ink across a good share of the widest ink run."""
    h, w = b.shape
    pr = (b > 0).sum(axis=1)
    thr = max(frac * pr.max(), 0.25 * w)
    rows = pr >= thr
    runs, i = [], 0
    while i < h:
        if rows[i]:
            j = i
            while j + 1 < h and rows[j + 1]:
                j += 1
            pk = i + int(np.argmax(pr[i:j + 1]))
            lim = 0.6 * pr[pk]          # the line itself, not what touches it
            a = pk
            while a - 1 >= i and pr[a - 1] >= lim:
                a -= 1
            c = pk
            while c + 1 <= j and pr[c + 1] >= lim:
                c += 1
            runs.append((i, j, (a + c) / 2.0, c - a + 1))
            i = j + 1
        else:
            i += 1
    return runs                    # [(y0,y1,peak,thick), ...] inclusive


def mend_rows(runs, tol=0.25):
    """Put back a staff line the profile missed.

    Lyrics or a beam lying along a line can push its row below the threshold,
    and then the staff has four lines and is thrown away. Where one gap in a
    run of lines is twice its neighbours, insert the line that belongs there.
    """
    if len(runs) < 3:
        return runs
    cs = [(float(pk), a, c, tk) for a, c, pk, tk in runs]
    out = [runs[0]]
    for i in range(1, len(cs)):
        g = cs[i][0] - cs[i - 1][0]
        near = []
        for j in range(max(1, i - 3), min(len(cs), i + 4)):
            if j == i:
                continue
            near.append(cs[j][0] - cs[j - 1][0])
        near = [x for x in near if 3 < x < 2.5 * g]
        if near:
            m = sorted(near)[len(near) // 2]
            if 3 < m and abs(g - 2 * m) <= tol * m:
                y = cs[i - 1][0] + g / 2.0
                tk = max(1, int(round((cs[i - 1][3] + cs[i][3]) / 2.0)))
                out.append((int(y), int(y), y, tk))
        out.append(runs[i])
    return out


def staves(runs, tol=0.22):
    """Group the line rows into 5-line staves with near-equal spacing.

    A run is measured at its darkest row, not its middle: where a beam or a
    thick line of lyrics touches a staff line the two merge into one tall run,
    and its middle sits well off the line itself.
    """
    cs = [(float(pk), tk) for a, c, pk, tk in runs]
    out, i = [], 0
    while i + 4 < len(cs):
        ys = [cs[i + k][0] for k in range(5)]
        gaps = [ys[k + 1] - ys[k] for k in range(4)]
        m = sum(gaps) / 4.0
        if m > 3 and all(abs(g - m) <= tol * m for g in gaps):
            th = max(1, int(round(sum(cs[i + k][1] for k in range(5)) / 5.0)))
            out.append(dict(ys=ys, sp=(ys[4] - ys[0]) / 4.0, top=ys[0], bot=ys[4], th=th))
            i += 5
        else:
            i += 1
    return out


def runlen(b):
    """Length of the vertical ink run through every pixel."""
    h, w = b.shape
    ink = (b > 0)
    up = np.zeros((h, w), np.int32)
    dn = np.zeros((h, w), np.int32)
    for y in range(h):
        up[y] = np.where(ink[y], (up[y - 1] if y else 0) + 1, 0)
    for y in range(h - 1, -1, -1):
        dn[y] = np.where(ink[y], (dn[y + 1] if y + 1 < h else 0) + 1, 0)
    return np.where(ink, up + dn - 1, 0)


def wipe_lines(b, sts, rl=None):
    """Erase the staff lines, keeping ink that is part of something taller."""
    o = b.copy()
    h, w = b.shape
    if rl is None:
        rl = runlen(b)
    for s in sts:
        lim = int(round(max(2, s['th'] * 2 + 1)))
        for y in s['ys']:
            y = int(round(y))
            a, c = max(0, y - s['th'] - 1), min(h - 1, y + s['th'] + 1)
            seg = o[a:c + 1]
            seg[(seg > 0) & (rl[a:c + 1] <= lim)] = 0
    return o


# ---------- noteheads ----------

def heads(nol, b, s, xlo=None, xhi=None, ledg=6):
    """Noteheads on staff s. Returns [(x, step, filled, w, h)] with step 0 = top line."""
    sp = s['sp']
    y0 = int(max(0, s['top'] - ledg * sp))
    y1 = int(min(nol.shape[0] - 1, s['bot'] + ledg * sp))
    x0 = int(xlo if xlo is not None else 0)
    x1 = int(xhi if xhi is not None else nol.shape[1] - 1)
    band = nol[y0:y1 + 1, x0:x1 + 1]

    p = cv2.copyMakeBorder(band, 1, 1, 1, 1, cv2.BORDER_CONSTANT, value=0)
    inv = (p == 0).astype(np.uint8)
    msk = np.zeros((inv.shape[0] + 2, inv.shape[1] + 2), np.uint8)
    cv2.floodFill(inv, msk, (0, 0), 0)
    filled = np.where(inv > 0, 255, p).astype(np.uint8)[1:-1, 1:-1]

    kw = max(3, int(round(0.78 * sp)) | 1)
    kh = max(3, int(round(0.70 * sp)) | 1)
    k = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (kw, kh))
    op = cv2.morphologyEx(filled, cv2.MORPH_OPEN, k)

    n, lab, stats, cent = cv2.connectedComponentsWithStats(op, 8)
    out = []
    for i in range(1, n):
        x, y, ww, hh, ar = stats[i]
        if ww < 0.95 * sp or ww > 2.2 * sp:
            continue
        if hh < 0.55 * sp or hh > 1.5 * sp:
            continue
        if ar < 0.42 * sp * sp:
            continue
        cx, cy = cent[i]
        # filled or hollow: darkness of the middle of the ORIGINAL ink
        r = max(1, int(round(0.18 * sp)))
        yy, xx = int(round(cy)), int(round(cx))
        sub = band[max(0, yy - r):yy + r + 1, max(0, xx - r):xx + r + 1]
        fil = (sub > 0).mean() > 0.6
        step = (s['top'] - (cy + y0)) / (sp / 2.0)
        out.append(dict(x=cx + x0, y=cy + y0, step=step, filled=bool(fil), w=ww, h=hh))
    out.sort(key=lambda d: d['x'])
    return out


# ---------- pitch ----------

LET = 'CDEFGAB'

def pitch(step, clef='G'):
    """step 0 = top staff line. Treble top line = F5, bass top line = A3."""
    base = ('F', 5) if clef == 'G' else ('A', 3)
    i = LET.index(base[0]) + int(round(step))
    oc = base[1] + (i // 7)
    return LET[i % 7], oc


def read_page(pdf, pageno, dpi=300, ink=None):
    g = page_img(pdf, pageno, dpi)
    if ink is None:
        b = binar(g)
    else:
        _, b = cv2.threshold(g, int(ink), 255, cv2.THRESH_BINARY_INV)
    b, ang = deskew(b)
    sts = staves(mend_rows(line_rows(b)))
    if not sts:
        # a pale scan: Otsu keeps only the darkest ink and the staff lines wash
        # out. Try a few plainer thresholds and take the first that finds staves.
        for t in (200, 215, 230):
            _, b2 = cv2.threshold(g, t, 255, cv2.THRESH_BINARY_INV)
            b2, ang2 = deskew(b2)
            s2 = staves(mend_rows(line_rows(b2)))
            if s2:
                b, ang, sts = b2, ang2, s2
                break
    nol = wipe_lines(b, sts)
    return dict(gray=g, bin=b, nol=nol, staves=sts, skew=ang)
