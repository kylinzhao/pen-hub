"""Measures every label on the 1x home screens: ink height in px and contrast against its own ground.
usage: python3 measure.py            (needs Pillow: python3 -m pip install Pillow)
Ink = pixels at least half covered. Ground = median of the lightest (dark ink) or darkest 30% (light ink) of the box.
Boxes hug each label and exclude icons, plate borders and the seal's star."""
import sys
from PIL import Image
def lum(c):
    f = lambda v: (v / 255) / 12.92 if v / 255 <= .03928 else ((v / 255 + .055) / 1.055) ** 2.4
    r, g, b = (f(v) for v in c); return .2126 * r + .7152 * g + .0722 * b
def middle(items, lo, hi):
    s = sorted(items, key=lambda t: lum(t[1])); part = s[int(len(s) * lo):int(len(s) * hi)]; return part[len(part) // 2][1]
def ratio(a, b):
    la, lb = sorted((lum(a), lum(b)), reverse=True); return (la + .05) / (lb + .05)
V1 = ("v1-home-1x.png", "dark", [(137, 203, 33, 51, "对话翻译"), (235, 301, 33, 51, "识图朗读"), (137, 203, 69, 87, "AI 聊天"), (235, 301, 69, 87, "语音速记"),
                                 (137, 203, 105, 123, "朗读"), (235, 301, 105, 123, "生词本"), (137, 203, 141, 159, "历史记录"), (235, 301, 141, 159, "设置")], (26, 90, 91, 110))
V2 = ("v2-home-1x.png", "light", [(144, 211, 64, 82, "对话翻译"), (239, 306, 64, 82, "识图朗读"), (32, 98, 106, 124, "AI 聊天"), (144, 211, 106, 124, "语音速记"),
                                  (239, 305, 106, 124, "朗读"), (32, 98, 150, 168, "生词本"), (144, 211, 150, 168, "历史记录"), (239, 305, 150, 168, "设置")], (30, 100, 12, 36))
V3 = ("v3-home-1x.png", "dark", [(144, 210, 62, 79, "对话翻译"), (239, 305, 62, 79, "识图朗读"), (31, 99, 105, 122, "AI 聊天"), (144, 210, 105, 122, "语音速记"),
                                 (239, 305, 105, 122, "朗读"), (31, 99, 149, 166, "生词本"), (144, 210, 149, 166, "历史记录"), (239, 305, 149, 166, "设置")], (28, 96, 45, 63))
def measure(px, mode, x0, x1, y0, y1): # the box is x0..x1-1, y0..y1-1
    cells = [((x, y), px[x, y]) for y in range(y0, y1) for x in range(x0, x1)]
    light = mode == "light"
    bg = middle(cells, 0, .3) if light else middle(cells, .7, 1)          # the usual ground
    inkc = middle(cells, .95, 1) if light else middle(cells, 0, .05)
    cover = lambda c: (lum(bg) - lum(c)) / (lum(bg) - lum(inkc))
    ground = [(None, c) for _, c in cells if -.05 < cover(c) < .05]       # pure ground: half-toned glyph edges would bias it
    worst = middle(ground, .9, 1) if light else middle(ground, 0, .1)      # lightest ground under light ink, darkest under dark ink
    ink = [(x, y) for (x, y), c in cells if cover(c) >= .5]
    w = max(x for x, _ in ink) - min(x for x, _ in ink) + 1; h = max(y for _, y in ink) - min(y for _, y in ink) + 1
    return w, h, ratio(inkc, bg), ratio(inkc, worst)
for path, mode, boxes, hero in (V1, V2, V3):
    px = Image.open(path).convert("RGB").load()
    out = [measure(px, mode, *b[:4]) + (b[4],) for b in boxes]
    hm = measure(px, mode, *hero) + ("查词典",)
    typ = [r for _, _, r, _, _ in out]; low = [r for _, _, _, r, _ in out]
    print(f"{path}: labels are 16 px type; ink {min(o[1] for o in out)}-{max(o[1] for o in out)} px tall, 63-64 px for four characters")
    print(f"   contrast {min(typ):.1f}-{max(typ):.1f}:1 on the usual ground, {min(low):.1f}:1 at the least favourable spot")
    for w, h, r, rw, name in out: print(f"   {name:<5} ink {w:>2}x{h} px  {r:4.1f}:1, {rw:4.1f}:1 on the least favourable ground")
    print(f"   查词典  ink {hm[0]}x{hm[1]} px  {hm[2]:.1f}:1, {hm[3]:.1f}:1 on the least favourable ground")
