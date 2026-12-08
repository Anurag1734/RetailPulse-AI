"""Render architecture/star_schema.png from star_schema.dbml.
Usage: python architecture/render_star_schema.py architecture/star_schema.dbml architecture/star_schema.png
Needs matplotlib."""
import re, sys
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import FancyBboxPatch, Rectangle

src, out = sys.argv[1], sys.argv[2]
text = open(src, encoding="utf-8").read()
tables = {}
for name, body in re.findall(r"Table (\w+) \{(.*?)\n\}", text, re.S):
    cols = []
    for line in body.strip().splitlines():
        line = line.strip()
        if not line or line.startswith("Note") or line.startswith("//"):
            continue
        parts = line.split()
        cols.append((parts[0], parts[1], "[pk]" in line))
    tables[name] = cols
refs = re.findall(r"Ref: (\w+)\.(\w+) > (\w+)\.(\w+)", text)

W = 22; RH = 1.45; HH = 2.4
pos = {  # x, top y
    "dim_product": (2, 96), "dim_seller": (27, 96), "dim_geography": (52, 96), "dim_customer": (77, 96),
    "fact_order_items": (2, 72), "fact_orders": (27, 72), "fact_reviews": (52, 72), "fact_payments": (77, 72),
    "dim_date": (27, 26),
}
grain = {"fact_order_items": "1 row / item line", "fact_orders": "1 row / order",
         "fact_reviews": "1 row / order (latest review)", "fact_payments": "1 row / payment",
         "dim_customer": "SCD2", "dim_seller": "SCD2", "dim_product": "SCD1", "dim_geography": "SCD1 · 1 row / ZIP prefix",
         "dim_date": "1 row / day"}
fks = {(t, c) for t, c, _, _ in refs}

fig, ax = plt.subplots(figsize=(20, 20), dpi=110)
ax.set_xlim(0, 101); ax.set_ylim(0, 101); ax.axis("off")
FACT, FACT_BG = "#1f4e79", "#eaf1f8"
DIM, DIM_BG = "#5b6b2f", "#f2f5ea"

box = {}
for name, cols in tables.items():
    x, top = pos[name]
    h = HH + RH * len(cols) + 0.6
    y = top - h
    box[name] = (x, y, W, h)
    fact = name.startswith("fact")
    hc, bg = (FACT, FACT_BG) if fact else (DIM, DIM_BG)
    ax.add_patch(FancyBboxPatch((x, y), W, h, boxstyle="round,pad=0,rounding_size=0.6", fc=bg, ec=hc, lw=1.6, zorder=3))
    ax.add_patch(Rectangle((x, top - HH), W, HH, fc=hc, ec=hc, zorder=4))
    ax.text(x + 0.8, top - HH / 2, name, color="white", fontsize=12, fontweight="bold", va="center", zorder=5, family="DejaVu Sans")
    ax.text(x + W - 0.8, top - HH / 2, grain[name], color="white", fontsize=7.5, va="center", ha="right", zorder=5)
    for i, (c, t, pk) in enumerate(cols):
        cy = top - HH - RH * (i + 0.5) - 0.3
        tag = "PK" if pk else ("FK" if (name, c) in fks else "")
        ax.text(x + 0.7, cy, tag, fontsize=7, color="#b03a2e" if pk else "#6c6c6c", fontweight="bold", va="center", zorder=5, family="DejaVu Sans Mono")
        ax.text(x + 2.6, cy, c, fontsize=8.5, va="center", zorder=5, family="DejaVu Sans Mono",
                fontweight="bold" if pk else "normal")
        ax.text(x + W - 0.7, cy, t, fontsize=7.5, color="#777", va="center", ha="right", zorder=5, family="DejaVu Sans Mono")

def anchor(name, toward_y):
    x, y, w, h = box[name]
    return (x + w / 2, y + h) if toward_y > y + h / 2 else (x + w / 2, y)

seen = set()
for t, c, d, dc in refs:
    if (t, d) in seen:
        continue
    seen.add((t, d))
    tx, ty, tw, th = box[t]; dx, dy, dw, dh = box[d]
    if abs((ty + th) - (dy + dh)) < 1:  # same row: connect side to side
        if tx < dx: p1, p2 = (tx + tw, ty + th - 8), (dx, dy + dh - 8)
        else: p1, p2 = (tx, ty + th - 8), (dx + dw, dy + dh - 8)
    else:
        p1 = anchor(t, dy + dh / 2); p2 = anchor(d, ty + th / 2)
    col = DIM if d == "dim_geography" else "#8a8a8a"
    ax.annotate("", xy=p2, xytext=p1, zorder=1,
                arrowprops=dict(arrowstyle="-|>", color=col, lw=1.2, alpha=0.75, connectionstyle="arc3,rad=0.0", shrinkA=0, shrinkB=0))

ax.text(1, 99.5, "RetailPulse AI — Star Schema", fontsize=20, fontweight="bold", va="top")
ax.text(1, 97.6 + 0.0, "", fontsize=1)
ax.text(100, 99.5, "Arrows point fact → dimension (many-to-one). Facts drill across on order_id.\nAll date FKs use the role-playing dim_date; unknown members use key -1.",
        fontsize=9, ha="right", va="top", color="#444")
plt.savefig(out, bbox_inches="tight", facecolor="white")
print("saved")
