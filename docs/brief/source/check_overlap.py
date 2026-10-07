"""Flag SVG <text> labels that horizontally overlap a neighbour on the same baseline.

Widths are estimated at 0.6 em/char (exact for the monospace label classes used here).
<g transform="translate(dx,dy)"> offsets are applied so labels in different panels of
the same figure are not compared against each other.
"""
import re, sys, html
FS = {"lbl": 11, "lblc": 11, "lbls": 11, "lblm": 10, "ital": 12}
TOK = re.compile(r'<g\b[^>]*>|</g>|<text class="(\w+)"([^>]*)>(.*?)</text>', re.S)
TR = re.compile(r'translate\(\s*([-\d.]+)\s*,\s*([-\d.]+)\s*\)')

src = open(sys.argv[1], encoding="utf8").read()
bad = 0
for i, fig in enumerate(re.findall(r"<svg\b.*?</svg>", src, re.S), 1):
    items, stack = [], [(0.0, 0.0)]
    for m in TOK.finditer(fig):
        tag = m.group(0)
        if tag.startswith("<g"):
            t = TR.search(tag)
            dx, dy = (float(t.group(1)), float(t.group(2))) if t else (0.0, 0.0)
            stack.append((stack[-1][0] + dx, stack[-1][1] + dy))
            continue
        if tag == "</g>":
            if len(stack) > 1:
                stack.pop()
            continue
        cls, attrs, txt = m.group(1), m.group(2), m.group(3)
        mx, my = re.search(r'\bx="([-\d.]+)"', attrs), re.search(r'\by="([-\d.]+)"', attrs)
        if not (mx and my):
            continue
        ox, oy = stack[-1]
        x, y = float(mx.group(1)) + ox, float(my.group(1)) + oy
        s = html.unescape(re.sub(r"<[^>]+>", "", txt)).strip()
        w = len(s) * 0.6 * FS.get(cls, 11)
        x0 = x - w / 2 if "middle" in attrs else x
        items.append((y, x0, x0 + w, s))
    items.sort()
    for a in range(len(items)):
        for b in range(a + 1, len(items)):
            ya, x0a, x1a, sa = items[a]
            yb, x0b, x1b, sb = items[b]
            if abs(ya - yb) > 7:
                break
            ov = min(x1a, x1b) - max(x0a, x0b)
            gap = x0b - x1a
            if len(sb) <= 2 and 3.0 < gap < 40.0:
                print(f"fig {i:2d}  y={ya:6.1f}  GAP {gap:5.1f}px before subscript {sb!r} after {sa!r}")
                bad += 1
                continue
            if ov > 4.5:
                print(f"fig {i:2d}  y={ya:6.1f}  overlap {ov:5.1f}px  {sa!r} [{x0a:.0f}..{x1a:.0f}] / {sb!r} [{x0b:.0f}..{x1b:.0f}]")
                bad += 1
print(f"\n{bad} overlapping label pair(s)")
sys.exit(1 if bad else 0)
