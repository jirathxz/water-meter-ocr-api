"""Build a negative set so Stage 1 precision is measurable, not assumed.

The pipeline's own dataset contains only genuine meter photos, so nothing has ever
been measured about what the SigLIP gate *rejects*. This adds two kinds of negative
to the Modal bundle:

  * masks/      - the polygon silhouette masks shipped alongside the dataset. They
                  are metre-shaped but are not photographs of a meter.
  * synthetic/  - blanks, solid colours, gradients, noise and defocus, i.e. the
                  degenerate uploads the quality gate is meant to catch.

Honest limitation: these are proxies. Real user uploads that are not meters (a
selfie, a receipt, a screenshot) are not available here, so specificity measured on
this set is indicative, not conclusive.
"""

import csv
import os
import random

import numpy as np
from PIL import Image, ImageFilter

random.seed(7)
np.random.seed(7)

OUT = "dataset/modal_bundle/negatives"
MASK_SRC = "dataset/masks"
N_MASKS = 100

os.makedirs(os.path.join(OUT, "masks"), exist_ok=True)
os.makedirs(os.path.join(OUT, "synthetic"), exist_ok=True)

manifest = []

mask_files = sorted(os.listdir(MASK_SRC))[:N_MASKS]
for name in mask_files:
    src = os.path.join(MASK_SRC, name)
    dst = os.path.join(OUT, "masks", name)
    Image.open(src).convert("RGB").save(dst, quality=90)
    manifest.append({"path": f"negatives/masks/{name}", "kind": "mask"})

SIZE = (480, 640)


def _save(img, name, kind):
    img.convert("RGB").save(os.path.join(OUT, "synthetic", name), quality=90)
    manifest.append({"path": f"negatives/synthetic/{name}", "kind": kind})


for i in range(12):
    colour = tuple(random.randint(0, 255) for _ in range(3))
    _save(Image.new("RGB", SIZE, colour), f"solid_{i:02d}.jpg", "solid")

for i in range(12):
    arr = np.random.randint(0, 256, (SIZE[1], SIZE[0], 3), dtype=np.uint8)
    _save(Image.fromarray(arr), f"noise_{i:02d}.jpg", "noise")

for i in range(10):
    gradient = np.tile(np.linspace(0, 255, SIZE[0], dtype=np.uint8), (SIZE[1], 1))
    arr = np.stack([gradient, gradient, gradient], axis=-1)
    _save(Image.fromarray(arr), f"gradient_{i:02d}.jpg", "gradient")

# Defocus: a real photo blurred past the point of readability, built from dataset
# imagery so it is not merely a flat field.
import glob

sources = sorted(glob.glob("dataset/images/*.jpg"))[:10]
for i, src in enumerate(sources):
    img = Image.open(src).convert("RGB").filter(ImageFilter.GaussianBlur(radius=28))
    _save(img, f"defocus_{i:02d}.jpg", "defocus")

# Background crops: genuine photographic content that is NOT the counter — grass,
# concrete and casing above and below the drum. These are the hard negatives, and
# without them a threshold would only be measured against easy synthetic material.
os.makedirs(os.path.join(OUT, "background"), exist_ok=True)
bg_sources = sorted(glob.glob("dataset/images/*.jpg"))[100:175]
for i, src in enumerate(bg_sources):
    img = Image.open(src).convert("RGB")
    w, h = img.size
    crop_w, crop_h = int(w * 0.55), int(h * 0.22)
    if i % 2 == 0:
        top = random.randint(0, max(0, int(h * 0.12) - 1))
    else:
        top = random.randint(int(h * 0.72), max(int(h * 0.72), h - crop_h - 1))
    left = random.randint(0, max(0, w - crop_w - 1))
    crop = img.crop((left, top, left + crop_w, top + crop_h))
    name = f"background_{i:02d}.jpg"
    crop.save(os.path.join(OUT, "background", name), quality=90)
    manifest.append({"path": f"negatives/background/{name}", "kind": "background"})

with open("dataset/modal_bundle/negatives_manifest.json", "w", encoding="utf-8") as handle:
    import json

    json.dump(manifest, handle, indent=2)

by_kind = {}
for row in manifest:
    by_kind[row["kind"]] = by_kind.get(row["kind"], 0) + 1
print("negatives:", len(manifest), by_kind)
total = sum(
    os.path.getsize(os.path.join(root, f))
    for root, _, files in os.walk(OUT)
    for f in files
)
print(f"payload: {total / 1e6:.1f} MB")
