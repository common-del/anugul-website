"""Read the printed school score (and top-school score) off every parent
report-card PDF in public/data/cards. The PDFs are flat JPEG scans (no text
layer), so we read the chart instead of the digits:
  * 1-page cards (7 blocks): bar chart 1..10; our school = the GREY bar,
    top school = the BLACK bar.
  * 2-page cards (Anugola block): star rows; our school = count of GREY stars,
    top school = count of BLACK stars.
Output: CSV udise,layout,pdf_school,pdf_top,note
"""
import csv, os, sys
import numpy as np
import pypdfium2 as pdfium

ROOT = sys.argv[1]
OUT = sys.argv[2]
CARDS = os.path.join(ROOT, "public", "data", "cards")

def render(path, width=828):
    pdf = pdfium.PdfDocument(path)
    n = len(pdf)
    pg = pdf[0]
    scale = width / pg.get_width()
    img = pg.render(scale=scale).to_numpy()[:, :, :3].astype(int)
    pdf.close()
    return n, img

def runs(mask_cols, min_w):
    out, start = [], None
    for i, v in enumerate(list(mask_cols) + [False]):
        if v and start is None:
            start = i
        elif not v and start is not None:
            if i - start >= min_w:
                out.append((start, i))
            start = None
    return out

def grey(img):  # mid grey, low saturation
    r, g, b = img[..., 0], img[..., 1], img[..., 2]
    return (r > 110) & (r < 200) & (abs(r - g) < 20) & (abs(g - b) < 20)

def black(img):
    return img.max(axis=2) < 60

def bars(img):
    H, W = img.shape[:2]
    reg = img[int(0.45 * H):int(0.90 * H), :]
    out = {}
    for name, fn in (("grey", grey), ("black", black)):
        colcount = fn(reg).sum(axis=0)
        rr = runs(colcount > 25, 30)  # bars are ~74px wide at 828px
        out[name] = [round((a + b) / 2 / W * 828) for a, b in rr]
    def idx(xc):
        return int(round((xc - 87) / (673 / 9))) + 1
    g = [idx(x) for x in out["grey"]]
    b = [idx(x) for x in out["black"]]
    return g, b

def dgrey(img):  # filled star grey (darker than empty-star outlines)
    r, g, b = img[..., 0], img[..., 1], img[..., 2]
    return (r > 90) & (r < 170) & (abs(r - g) < 15) & (abs(g - b) < 15)

def star_band(img):
    """Row band of the 'our school' star row: rows in 0.25-0.5H with many
    filled-grey pixels. None if this card has no star row (bar layout)."""
    H = img.shape[0]
    y0 = int(0.25 * H)
    rr = runs(dgrey(img[y0:int(0.5 * H)]).sum(axis=1) > 25, 8)
    for a, b in rr:
        a, b = a + y0, b + y0
        if any(15 <= r[1] - r[0] < 45 for r in runs(dgrey(img[a:b]).sum(axis=0) > 3, 6)):
            return (a, b)
    return None

def stars(img, band):
    H = img.shape[0]
    a, b = band
    school = len([r for r in runs(dgrey(img[a:b]).sum(axis=0) > 3, 6) if 15 <= r[1] - r[0] < 45])
    # top-school row: first band of star-dense black rows below ours
    reg = black(img[b + 8:b + int(0.1 * H)])
    rr = runs(reg.sum(axis=1) > 150, 8)
    top = None
    if rr:
        y1, y2 = rr[0]
        top = len([r for r in runs(reg[y1:y2].sum(axis=0) > 3, 10) if 18 <= r[1] - r[0] < 60])  # stars ~22-30px; trophy/text narrower
    return school, top

rows = []
for f in sorted(os.listdir(CARDS)):
    u = f[:-4]
    n, img = render(os.path.join(CARDS, f))
    band = star_band(img)
    gs, bs = stars(img, band) if band else (0, None)
    if gs:
        rows.append([u, f"stars-{n}p", gs, bs, ""])
        continue
    if n == 1:
        g, b = bars(img)
        note = "" if (len(g) <= 1 and len(b) == 1) else f"grey={g} black={b}"
        school = g[0] if len(g) == 1 else (b[0] if (not g and len(b) == 1) else None)
        if not g and len(b) == 1:
            note = (note + " no-grey-bar(school may be top)").strip()
        rows.append([u, "bars", school, b[0] if len(b) == 1 else None, note])
    else:
        rows.append([u, f"unknown-{n}p", None, None, "no star row and not 1-page"])
with open(OUT, "w", newline="") as fh:
    w = csv.writer(fh)
    w.writerow(["udise", "layout", "pdf_school", "pdf_top", "note"])
    w.writerows(rows)
print("wrote", len(rows))
