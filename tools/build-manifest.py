#!/usr/bin/env python3
"""Regenerate assets/data/photos.js from the image folders.

Each subfolder of
    assets/images/projects/black-and-white/
    assets/images/projects/colors/
is one collection. The folder name is the collection name on the site.

Workflow:
    1. Drop a folder of photos into black-and-white/ or colors/.
    2. (Optional) add the folder name to the "order" list in collections.json
       to control where it sits on the site; otherwise it goes to the end.
    3. python3 tools/build-manifest.py

Add a filename to HIDDEN to keep it in the repo but off the site.
"""
import json, os
from PIL import Image

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TONES = {  # key: (label, folder)
    "bw": ("Black & white", "assets/images/projects/black-and-white"),
    "color": ("Colors", "assets/images/projects/colors"),
}
PREVIEW = "assets/images/preview"
HIDDEN = set()

coll_path = os.path.join(ROOT, "assets/data/collections.json")
coll_cfg = json.load(open(coll_path)) if os.path.exists(coll_path) else {}
ordered = coll_cfg.get("order", []) if isinstance(coll_cfg, dict) else []
HIDDEN_COLLECTIONS = set(coll_cfg.get("hidden", [])) if isinstance(coll_cfg, dict) else set()
titles_path = os.path.join(ROOT, "assets/data/titles.json")
titles = json.load(open(titles_path)) if os.path.exists(titles_path) else {}

photos = []
seen_collections = []
IMAGE_EXTS = (".webp", ".jpg", ".jpeg", ".png")

for tone, (_, folder) in TONES.items():
    d = os.path.join(ROOT, folder)
    if not os.path.isdir(d):
        continue
    for sub in sorted(os.listdir(d)):
        if sub.startswith(".") or sub.startswith("_") or sub in HIDDEN_COLLECTIONS:
            continue
        sub_path = os.path.join(d, sub)
        if not os.path.isdir(sub_path):
            continue
        if sub not in seen_collections:
            seen_collections.append(sub)
        for f in sorted(os.listdir(sub_path)):
            if not f.lower().endswith(IMAGE_EXTS) or f in HIDDEN:
                continue
            src_path = os.path.join(sub_path, f)
            im = Image.open(src_path)
            w, h = im.size
            stem = os.path.splitext(f)[0].replace(" ", "-")
            # scope preview by tone/collection so two trips with the same scan
            # filename (common with 35mm roll numbering) don't overwrite each other
            prev_rel = f"{PREVIEW}/{tone}/{sub}/{stem}.webp"
            prev = os.path.join(ROOT, prev_rel)
            if not os.path.exists(prev) or os.path.getmtime(prev) < os.path.getmtime(src_path):
                os.makedirs(os.path.dirname(prev), exist_ok=True)
                small = im.convert("RGB"); small.thumbnail((1400, 1400), Image.LANCZOS)
                small.save(prev, "WEBP", quality=80)
            photos.append({
                "src": f"{folder}/{sub}/{f}", "w": w, "h": h,
                "tone": tone, "collection": sub,
                "title": titles.get(f, ""), "preview": prev_rel,
            })

# Final collection order: items from collections.json first (in that order),
# then any new folders not yet listed, in the order discovered.
names = [n for n in ordered if n in seen_collections]
names += [n for n in seen_collections if n not in names]

# Card covers: the photo named in collections.json "covers" (else the first horizontal one),
# with the white film border and frame line cropped off, saved to preview/covers/<name>.webp
import re as _re, sys as _sys
_sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from film_border import film_box
covers_cfg = coll_cfg.get("covers", {}) if isinstance(coll_cfg, dict) else {}
cover_paths, cover_srcs = {}, {}
for name in names:
    group = [p for p in photos if p["collection"] == name]
    want = covers_cfg.get(name)
    pick = next((p for p in group if want and p["src"].endswith("/" + want)), None) \
        or next((p for p in group if p["w"] >= p["h"]), None) or (group[0] if group else None)
    if not pick:
        continue
    cover_srcs[name] = pick["src"]   # the collection page shows this photo first
    src_path = os.path.join(ROOT, pick["src"])
    slug = _re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-")
    rel = f"{PREVIEW}/covers/{slug}.webp"
    out = os.path.join(ROOT, rel)
    meta = out + ".src"
    stale = not os.path.exists(out) or not os.path.exists(meta) or open(meta).read() != pick["src"]
    if stale:
        os.makedirs(os.path.dirname(out), exist_ok=True)
        im = Image.open(src_path).convert("RGB").crop(film_box(src_path))
        im.thumbnail((1800, 1800), Image.LANCZOS)
        im.save(out, "WEBP", quality=82)
        open(meta, "w").write(pick["src"])
    cover_paths[name] = f"{rel}?v={int(os.path.getmtime(out))}"   # changes when the cover changes, so browsers refetch it

# Work projects: each subfolder of assets/images/work/ is one project page.
# collections.json "work" can crop a photo, centre a transparent render on a background,
# fix the first rows, and pick the card cover. Edited copies go to preview/work/<folder>/; originals are untouched.
WORK_DIR = "assets/images/work"
work_cfg_all = coll_cfg.get("work", {}) if isinstance(coll_cfg, dict) else {}

def edited(im, e):
    if "crop" in e:
        return im.crop(tuple(e["crop"]))
    if e.get("center"):
        rgba = im.convert("RGBA"); obj = rgba.crop(rgba.getchannel("A").getbbox())
        H = obj.height / e.get("fill", .8); W = H * e.get("ratio", 1.7778)
        if obj.width / W > e.get("fill", .8):             # wide object: size by width instead
            W = obj.width / e.get("fill", .8); H = W / e.get("ratio", 1.7778)
        canvas = Image.new("RGB", (int(W), int(H)), e.get("bg", "#ececec"))
        canvas.paste(obj, ((canvas.width - obj.width) // 2, (canvas.height - obj.height) // 2), obj)
        return canvas
    return im

work_photos, work_covers = {}, {}
for proj in sorted(os.listdir(os.path.join(ROOT, WORK_DIR))):
    pdir = os.path.join(ROOT, WORK_DIR, proj)
    if proj.startswith(".") or not os.path.isdir(pdir):
        continue
    cfg = work_cfg_all.get(proj, {})
    edits = cfg.get("edits", {})
    stale_dir = os.path.join(ROOT, PREVIEW, "work", proj)
    items = {}
    for f in sorted(os.listdir(pdir), key=str.lower):
        if not f.lower().endswith(IMAGE_EXTS) or f in HIDDEN:
            continue
        src_path = os.path.join(pdir, f)
        im = Image.open(src_path)
        stem = os.path.splitext(f)[0].replace(" ", "-")
        prev_rel = f"{PREVIEW}/work/{proj}/{stem}.webp"
        prev = os.path.join(ROOT, prev_rel)
        src_rel = f"{WORK_DIR}/{proj}/{f}"
        e = edits.get(f)
        stamp = os.path.join(ROOT, PREVIEW, "work", proj, stem + ".edit")
        e_key = json.dumps(e, sort_keys=True) if e else ""
        old_key = open(stamp).read() if os.path.exists(stamp) else ""
        if e:
            full_rel = f"{PREVIEW}/work/{proj}/{stem}-full.webp"
            full = os.path.join(ROOT, full_rel)
            if not os.path.exists(full) or old_key != e_key or os.path.getmtime(full) < os.path.getmtime(src_path):
                os.makedirs(os.path.dirname(full), exist_ok=True)
                out = edited(im, e); out.thumbnail((3000, 3000), Image.LANCZOS)
                out.save(full, "WEBP", quality=86)
                if os.path.exists(prev): os.remove(prev)
                open(stamp, "w").write(e_key)
            im = Image.open(full); src_rel = full_rel; src_path = full
        elif old_key:
            os.remove(stamp)
            if os.path.exists(prev): os.remove(prev)
        w, h = im.size
        alpha = "A" in im.getbands() and im.getchannel("A").getextrema()[0] < 255
        if not os.path.exists(prev) or os.path.getmtime(prev) < os.path.getmtime(src_path):
            os.makedirs(os.path.dirname(prev), exist_ok=True)
            small = im.convert("RGBA" if alpha else "RGB"); small.thumbnail((1400, 1400), Image.LANCZOS)
            small.save(prev, "WEBP", quality=80)
        items[f] = {"src": src_rel, "w": w, "h": h, "preview": prev_rel, "alpha": alpha}
    if not items:
        continue
    # fixed rows first (row number in "row"), then everything else in file order
    proj_list, used = [], set()
    for k, row in enumerate(cfg.get("rows", [])):
        for f in row:
            if f in items and f not in used:
                proj_list.append({**items[f], "row": k}); used.add(f)
    proj_list += [items[f] for f in items if f not in used]
    work_photos[proj] = proj_list
    want = cfg.get("cover")
    pick = items.get(want) or next((p for p in proj_list if p["w"] >= p["h"] and not p["alpha"]), proj_list[0])
    work_covers[proj] = pick["preview"]

with open(os.path.join(ROOT, "assets/data/photos.js"), "w") as fh:
    fh.write("// Generated by tools/build-manifest.py; do not edit by hand.\n")
    fh.write("window.TONES = " + json.dumps({k: v[0] for k, v in TONES.items()}) + ";\n")
    fh.write("window.COLLECTIONS = " + json.dumps(names) + ";\n")
    fh.write("window.COVERS = " + json.dumps(cover_paths) + ";\n")
    fh.write("window.COVER_SRC = " + json.dumps(cover_srcs) + ";\n")
    fh.write("window.LABEL_SHADOW = " + json.dumps(coll_cfg.get("label_shadow", []) if isinstance(coll_cfg, dict) else []) + ";\n")
    fh.write("window.WORK_PHOTOS = " + json.dumps(work_photos) + ";\n")
    fh.write("window.WORK_COVERS = " + json.dumps(work_covers) + ";\n")
    notes_path = os.path.join(ROOT, "assets/data/notes.json")
    notes = json.load(open(notes_path)) if os.path.exists(notes_path) else {}
    notes = {k: v for k, v in notes.items() if k != "_note"}
    fh.write("window.NOTES = " + json.dumps(notes, ensure_ascii=False, indent=1) + ";\n")
    fh.write("window.PHOTOS = " + json.dumps(photos, indent=1) + ";\n")

# bump the ?v= number in index.html so browsers fetch the new photos.js
import re, time
ix = os.path.join(ROOT, "index.html")
html = open(ix).read()
html = re.sub(r'photos\.js\?v=[0-9]+', f'photos.js?v={int(time.time())}', html)
open(ix, "w").write(html)

by = {}
for p in photos:
    by.setdefault((p["tone"], p["collection"]), 0)
    by[(p["tone"], p["collection"])] += 1
for k, v in sorted(by.items(), key=str):
    print(k, v)

unordered = [n for n in seen_collections if n not in ordered]
if unordered:
    print("New collections (not yet in collections.json order):", unordered)
