"""Notehead finding by template matching, so touching glyphs are not lost."""
import numpy as np, cv2, scan


def band_of(nol, s, ledg=3.4, xlo=None, xhi=None):
    sp = s['sp']
    y0 = int(max(0, s['top'] - ledg * sp))
    y1 = int(min(nol.shape[0] - 1, s['bot'] + ledg * sp))
    x0 = int(xlo if xlo is not None else 0)
    x1 = int(xhi if xhi is not None else nol.shape[1] - 1)
    return nol[y0:y1 + 1, x0:x1 + 1], x0, y0


def holefill(band):
    p = cv2.copyMakeBorder(band, 1, 1, 1, 1, cv2.BORDER_CONSTANT, value=0)
    inv = (p == 0).astype(np.uint8)
    msk = np.zeros((inv.shape[0] + 2, inv.shape[1] + 2), np.uint8)
    cv2.floodFill(inv, msk, (0, 0), 0)
    out = np.where(inv > 0, 255, p).astype(np.uint8)
    return out[1:-1, 1:-1]


def seeds(filled, sp):
    """Confident, well-separated noteheads, by morphological opening."""
    kw = max(3, int(round(0.78 * sp)) | 1)
    kh = max(3, int(round(0.70 * sp)) | 1)
    k = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (kw, kh))
    op = cv2.morphologyEx(filled, cv2.MORPH_OPEN, k)
    n, lab, st, ce = cv2.connectedComponentsWithStats(op, 8)
    out = []
    for i in range(1, n):
        x, y, w, h, ar = st[i]
        if 1.0 * sp <= w <= 1.7 * sp and 0.70 * sp <= h <= 1.25 * sp and ar > 0.5 * sp * sp:
            out.append((ce[i][0], ce[i][1]))
    return out


def template(filled, sp, pts):
    tw, th = int(round(1.45 * sp)) | 1, int(round(1.12 * sp)) | 1
    hw, hh = tw // 2, th // 2
    acc, n = np.zeros((th, tw), np.float64), 0
    for cx, cy in pts:
        x, y = int(round(cx)), int(round(cy))
        if x - hw < 0 or y - hh < 0 or x + hw + 1 > filled.shape[1] or y + hh + 1 > filled.shape[0]:
            continue
        acc += filled[y - hh:y + hh + 1, x - hw:x + hw + 1]
        n += 1
    if n < 3:
        # fall back on a drawn ellipse
        t = np.zeros((th, tw), np.uint8)
        cv2.ellipse(t, (hw, hh), (int(0.68 * sp), int(0.50 * sp)), -20, 0, 360, 255, -1)
        return t
    return (acc / n).astype(np.uint8)


def nms(res, sp, thr):
    pts = []
    r = res.copy()
    rad = max(2, int(round(0.62 * sp)))
    while True:
        _, mx, _, loc = cv2.minMaxLoc(r)
        if mx < thr:
            break
        pts.append((loc[0], loc[1], mx))
        x0, x1 = max(0, loc[0] - rad), min(r.shape[1], loc[0] + rad + 1)
        y0, y1 = max(0, loc[1] - rad), min(r.shape[0], loc[1] + rad + 1)
        r[y0:y1, x0:x1] = -1
    return pts


def hrun(b):
    return scan.runlen(b.T).T


def wipe_ledgers(band, sp):
    out = band.copy()
    out[(hrun(band) > 2.0 * sp) & (scan.runlen(band) <= 0.26 * sp)] = 0
    return out


def seal(band, sp, th=3, f=None):
    """Re-join what the staff-line wipe cut: close vertically, then a touch all round."""
    kv = cv2.getStructuringElement(cv2.MORPH_RECT, (1, max(3, 2 * int(th) + 3)))
    b = cv2.morphologyEx(band, cv2.MORPH_CLOSE, kv)
    import os
    if f is None:
        f = float(os.environ.get('SEALF', '0.45'))
    if f <= 0:
        return b
    k = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (max(3, int(round(f * sp)) | 1),) * 2)
    return cv2.morphologyEx(b, cv2.MORPH_CLOSE, k)


def runwidth(img, cx, cy, sp=None):
    """Width of the notehead at its middle row; hollow heads are measured edge to edge."""
    y, x = int(round(cy)), int(round(cx))
    if y < 0 or y >= img.shape[0] or x < 0 or x >= img.shape[1]:
        return 0
    if img[y, x]:
        a = x
        while a - 1 >= 0 and img[y, a - 1]:
            a -= 1
        b = x
        while b + 1 < img.shape[1] and img[y, b + 1]:
            b += 1
        return b - a + 1
    if sp is None:
        return 0
    w = int(round(1.2 * sp))
    lo, hi = max(0, x - w), min(img.shape[1] - 1, x + w)
    xs = np.nonzero(img[y, lo:hi + 1])[0]
    if len(xs) < 2:
        return 0
    left = [v for v in xs if v + lo < x]
    right = [v for v in xs if v + lo > x]
    if not left or not right:
        return 0
    return (max(right) - min(left)) + 1


def heads(nol, s, ledg=3.4, xlo=None, xhi=None, thr=0.62, tmpl=None):
    sp = s['sp']
    band, x0, y0 = band_of(nol, s, ledg, xlo, xhi)
    filled = holefill(seal(band, sp, s['th']))
    t = tmpl if tmpl is not None else template(filled, sp, seeds(filled, sp))
    th, tw = t.shape
    res = cv2.matchTemplate(filled, t, cv2.TM_CCOEFF_NORMED)
    # a hollow head whose outline the staff-line wipe broke open will not hole-fill;
    # a closing the size of its hollow does fill it
    kb = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (max(3, int(round(0.78 * sp)) | 1),) * 2)
    res2 = cv2.matchTemplate(cv2.morphologyEx(seal(band, sp, s.get('th', 3)), cv2.MORPH_CLOSE, kb),
                             t, cv2.TM_CCOEFF_NORMED)
    pts = nms(res, sp, thr)
    for px, py, sc in nms(res2, sp, max(thr, 0.70)):
        if not any(abs(px - a) < 0.65 * sp and abs(py - b) < 0.65 * sp for a, b, _ in pts):
            pts.append((px, py, sc))
    out = []
    for px, py, sc in pts:
        cx, cy = px + tw / 2.0, py + th / 2.0
        r = max(1, int(round(0.18 * sp)))
        yy, xx = int(round(cy)), int(round(cx))
        sub = band[max(0, yy - r):yy + r + 1, max(0, xx - r):xx + r + 1]
        fil = (sub > 0).mean() > 0.6
        step = (s['top'] - (cy + y0)) / (sp / 2.0)
        out.append(dict(x=cx + x0, y=cy + y0, step=step, filled=bool(fil), score=sc,
                        rw=runwidth(filled, cx, cy, sp) / sp, w=int(1.3 * sp), h=int(sp)))
    out.sort(key=lambda d: d['x'])
    return out, t


def page_template(r, staves_idx, ledg=3.4):
    """One template for the whole page, from every staff's confident heads."""
    sp = r['staves'][staves_idx[0]]['sp']
    pts, imgs = [], []
    tw, th = int(round(1.45 * sp)) | 1, int(round(1.12 * sp)) | 1
    hw, hh = tw // 2, th // 2
    acc, n = np.zeros((th, tw), np.float64), 0
    for si in staves_idx:
        s = r['staves'][si]
        band, x0, y0 = band_of(r['nol'], s, ledg)
        filled = holefill(seal(band, s['sp'], s['th']))
        for cx, cy in seeds(filled, s['sp']):
            x, y = int(round(cx)), int(round(cy))
            if x - hw < 0 or y - hh < 0 or x + hw + 1 > filled.shape[1] or y + hh + 1 > filled.shape[0]:
                continue
            acc += filled[y - hh:y + hh + 1, x - hw:x + hw + 1]
            n += 1
    if n < 3:
        t = np.zeros((th, tw), np.uint8)
        cv2.ellipse(t, (hw, hh), (int(0.68 * sp), int(0.50 * sp)), -20, 0, 360, 255, -1)
        return t
    return (acc / n).astype(np.uint8)


def wholes(nol, s, ledg=3.4, xlo=None, xhi=None):
    """Whole and half noteheads: a wide oval with no filled middle, read before sealing
    so that the arcs the staff-line wipe leaves are still separate."""
    sp = s['sp']
    band, x0, y0 = band_of(nol, s, ledg, xlo, xhi)
    band = wipe_ledgers(band, sp)
    n, lab, st, ce = cv2.connectedComponentsWithStats((band > 0).astype(np.uint8), 8)
    out = []
    for i in range(1, n):
        x, y, w, h, ar = st[i]
        if not (1.3 * sp <= w <= 2.6 * sp and 0.75 * sp <= h <= 1.45 * sp):
            continue
        if ar < 0.3 * w * h:
            continue
        cx, cy = ce[i][0], ce[i][1]
        yy, xx = int(round(cy)), int(round(cx))
        if band[yy, xx]:                       # a notehead's middle is empty
            continue
        if not (1.1 * sp <= runwidth(band, cx, cy, sp) <= 2.4 * sp):
            continue
        step = (s['top'] - (cy + y0)) / (sp / 2.0)
        out.append(dict(x=cx + x0, y=cy + y0, step=step, filled=False, score=0.95,
                        rw=1.5, w=int(1.6 * sp), h=int(sp)))
    arcs = []
    for i in range(1, n):
        x, y, w, h, ar = st[i]
        if 0.30 * sp <= w <= 1.05 * sp and 0.70 * sp <= h <= 1.45 * sp and ar > 0.3 * w * h:
            arcs.append((ce[i][0], ce[i][1]))
    for a in range(len(arcs)):
        for b in range(a + 1, len(arcs)):
            p, q = arcs[a], arcs[b]
            if abs(p[1] - q[1]) > 0.3 * sp:
                continue
            d = abs(p[0] - q[0])
            if not (0.6 * sp <= d <= 1.8 * sp):
                continue
            cx, cy = (p[0] + q[0]) / 2.0, (p[1] + q[1]) / 2.0
            if any(abs(o['x'] - (cx + x0)) < 0.7 * sp and abs(o['y'] - (cy + y0)) < 0.6 * sp
                   for o in out):
                continue
            step = (s['top'] - (cy + y0)) / (sp / 2.0)
            out.append(dict(x=cx + x0, y=cy + y0, step=step, filled=False, score=0.92,
                            rw=1.5, w=int(1.6 * sp), h=int(sp)))
    out.sort(key=lambda d: d['x'])
    return out


def hollows(nol, s, ledg=3.0, xlo=None, xhi=None):
    """Hollow noteheads found by their enclosed hole, whatever else touches them."""
    sp = s['sp']
    band, x0, y0 = band_of(nol, s, ledg, xlo, xhi)
    f = seal(band, sp, s.get('th', 3))
    p = cv2.copyMakeBorder(f, 1, 1, 1, 1, cv2.BORDER_CONSTANT, value=0)
    bg = (p == 0).astype(np.uint8)
    n, lab, st, ce = cv2.connectedComponentsWithStats(bg, 4)
    outer = lab[0, 0]
    out = []
    for i in range(1, n):
        if i == outer:
            continue
        x, y, w, h, ar = st[i]
        if not (0.25 * sp <= w <= 1.05 * sp and 0.16 * sp <= h <= 0.9 * sp):
            continue
        if w < 1.05 * h:
            continue
        cx, cy = ce[i][0] - 1, ce[i][1] - 1
        rw = runwidth(f, cx, cy, sp)
        if not (1.05 * sp <= rw <= 2.4 * sp):
            continue
        step = (s['top'] - (cy + y0)) / (sp / 2.0)
        out.append(dict(x=cx + x0, y=cy + y0, step=step, filled=False, score=0.93,
                        rw=rw / sp, w=int(1.4 * sp), h=int(sp)))
    out.sort(key=lambda d: d['x'])
    return out


def ledger_mask(nol, s, ledg=3.4, xlo=None, xhi=None):
    """Where short thin horizontal lines are: ledger lines."""
    sp = s['sp']
    band, x0, y0 = band_of(nol, s, ledg, xlo, xhi)
    m = (hrun(band) > 1.35 * sp) & (scan.runlen(band) <= 0.35 * sp)
    return m, x0, y0


def needs_ledger(step):
    return step >= 2 or step <= -10


def has_ledger(m, x0, y0, sp, x, y):
    a, b = int(max(0, y - y0 - 2.6 * sp)), int(min(m.shape[0] - 1, y - y0 + 2.6 * sp))
    c, d = int(max(0, x - x0 - 1.35 * sp)), int(min(m.shape[1] - 1, x - x0 + 1.35 * sp))
    if a > b or c > d:
        return False
    return bool(m[a:b + 1, c:d + 1].any())
