import json, sys
from pathlib import Path
from PIL import Image, ImageDraw
d = Path(sys.argv[1]); out = sys.argv[2]; ids = sys.argv[3:]
m = json.loads((d / "manifest.json").read_text("utf-8"))
C = m["canvas"][0]; S = 260
def frame(a, i):
    e = m["actions"][a]; w, h = e["cell"]; c = e["cols"]
    sh = Image.open(d / e["file"])
    f = sh.crop(((i % c) * w, (i // c) * h, (i % c) * w + w, (i // c) * h + h))
    full = Image.new("RGBA", (C, C)); full.paste(f, tuple(e["offset"])); return full
rows = []
for a in ids or list(m["actions"]):
    n = m["actions"][a]["frames"]
    picks = [0, n // 4, n // 2, 3 * n // 4]
    row = Image.new("RGB", (S * 8, S))
    for j, i in enumerate(picks):
        f = frame(a, i).resize((S, S), Image.LANCZOS)
        for k, bg in enumerate([(30, 30, 40), None]):
            if bg is None:
                b = Image.new("RGBA", (S, S), (255, 255, 255, 255)); dr = ImageDraw.Draw(b)
                for y in range(0, S, 20):
                    for x in range(0, S, 20):
                        if (x // 20 + y // 20) % 2: dr.rectangle([x, y, x + 19, y + 19], fill=(200, 205, 215))
            else:
                b = Image.new("RGBA", (S, S), bg + (255,))
            b.alpha_composite(f); row.paste(b.convert("RGB"), ((j * 2 + k) * S, 0))
    ImageDraw.Draw(row).text((4, 4), a, fill=(255, 80, 80))
    rows.append(row)
W = Image.new("RGB", (S * 8, S * len(rows)))
for i, r in enumerate(rows): W.paste(r, (0, i * S))
W.save(out)
