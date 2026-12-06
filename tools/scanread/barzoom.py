"""Blow up one bar with its pitch lines named, so a flagged bar can be read for certain."""
import cv2, numpy as np, scan

NAME = 'CDEFGAB'


def zoom(pdf, pageno, staff_i, x0, x1, out, dpi=300, zf=3.0, up=4.0, dn=4.0):
    r = scan.read_page(pdf, pageno, dpi)
    s = r['staves'][staff_i]
    sp = s['sp']
    g = cv2.cvtColor(scan.page_img(pdf, pageno, dpi), cv2.COLOR_GRAY2BGR)
    a = int(max(0, s['top'] - up * sp))
    b = int(min(g.shape[0] - 1, s['bot'] + dn * sp))
    sub = g[a:b + 1, int(x0):int(x1)].copy()
    out_im = cv2.resize(sub, None, fx=zf, fy=zf, interpolation=cv2.INTER_CUBIC)
    # every pitch line and space, named
    for step in range(-14, 9):
        y = s['top'] - step * sp / 2.0
        if not (a <= y <= b):
            continue
        yy = int((y - a) * zf)
        i = NAME.index('F') + step
        nm = '%s%d' % (NAME[i % 7], 5 + (i // 7))
        col = (210, 210, 255) if step % 2 == 0 else (235, 245, 235)
        cv2.line(out_im, (0, yy), (out_im.shape[1], yy), col, 1)
        cv2.putText(out_im, nm, (2, yy - 3), cv2.FONT_HERSHEY_SIMPLEX, 0.45,
                    (0, 0, 220) if step % 2 == 0 else (0, 140, 0), 1)
    cv2.imwrite(out, out_im)
    return out
