from PIL import Image

def _scan(px, w, h, rng, horiz, limit):
    """How many lines from one edge are film border: paper white, then the thin dark frame line."""
    k = 0; white = 0; dark = 0
    for i in rng:
        if k >= limit: break
        vals = [px[x, i] for x in range(w)] if horiz else [px[i, y] for y in range(h)]
        n = len(vals); m = sum(vals) / n; s = (sum((v - m) ** 2 for v in vals) / n) ** .5
        if not dark and m > 195 and s < 20: white += 1; k += 1; continue
        if m < 120 and s < 45 and dark < 10: dark += 1; k += 1; continue
        break
    return k if (white or dark >= 1) else 0

def film_box(path, maxfrac=0.09):
    """Crop box (l, t, r, b) in full-size pixels that drops white film borders and frame lines."""
    im = Image.open(path).convert("L"); W, H = im.size
    box = [0, 0, W, H]
    for _ in range(3):                                   # repeat: white, line, white again...
        sub = im.crop(box); sw, sh = sub.size
        sm = sub.resize((max(1, sw // 4), max(1, sh // 4))); w, h = sm.size; px = sm.load()
        lw, lh = int(w * maxfrac), int(h * maxfrac)
        t = _scan(px, w, h, range(h), True, lh); b = _scan(px, w, h, range(h - 1, -1, -1), True, lh)
        l = _scan(px, w, h, range(w), False, lw); r = _scan(px, w, h, range(w - 1, -1, -1), False, lw)
        if not (t or b or l or r): break
        f = sw / w
        box = [box[0] + l * f, box[1] + t * f, box[2] - r * f, box[3] - b * f]
    if box != [0, 0, W, H]:                              # small safety margin past the edge
        m = 0.008 * min(W, H)
        box = [box[0] + m * (box[0] > 0), box[1] + m * (box[1] > 0), box[2] - m * (box[2] < W), box[3] - m * (box[3] < H)]
    return tuple(int(round(v)) for v in box)
