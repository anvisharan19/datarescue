"""Joins the frames from record_demo.mjs into one small GIF."""

import json
import sys
from pathlib import Path

from PIL import Image

WIDTH = 800
KEEP = ["#a81c33", "#14603f", "#22265f", "#fbdbe3", "#dfe4ec", "#ffffff"]  # small but meaningful colours

frames = json.loads(Path(sys.argv[1]).read_text())
pictures = []
for file, _ in frames:
    p = Image.open(file).convert("RGB")
    pictures.append(p.resize((WIDTH, round(p.height * WIDTH / p.width)), Image.Resampling.LANCZOS))

# One palette for the whole clip, taken from every tenth frame, so colours don't flicker.
some = pictures[::10] + pictures[-1:]
some += [Image.new("RGB", (WIDTH, 60), colour) for colour in KEEP]
sheet = Image.new("RGB", (WIDTH, sum(p.height for p in some)))
top = 0
for p in some:
    sheet.paste(p, (0, top))
    top += p.height
palette = sheet.quantize(200)
small = [p.quantize(palette=palette, dither=Image.Dither.NONE) for p in pictures]
small[0].save(
    sys.argv[2], save_all=True, append_images=small[1:], duration=[ms for _, ms in frames], loop=0, optimize=True
)
seconds = sum(ms for _, ms in frames) / 1000
print(f"{sys.argv[2]}: {len(frames)} frames, {seconds:.0f}s, {Path(sys.argv[2]).stat().st_size // 1024} KB")
