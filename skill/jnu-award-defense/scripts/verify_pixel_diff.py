#!/usr/bin/env python3
"""Check decoded pixels of a local slide edit; coordinates are half-open."""
import argparse
import json
import sys
from pathlib import Path
import numpy as np
from PIL import Image

def check_depth(path, im):
    if im.mode not in {"1", "L", "LA", "P", "RGB", "RGBA"}:
        raise ValueError(f"Unsupported image mode for strict comparison: {im.mode}")
    if im.format == "PNG":
        with open(path, "rb") as f:
            header = f.read(29)
        if len(header) < 29 or header[24] > 8:
            raise ValueError("Only PNG images with at most 8 bits per channel supported")

def inspect(before, after, rects, mask, require_change=False):
    with Image.open(before) as a, Image.open(after) as b:
        check_depth(before, a)
        check_depth(after, b)
        if getattr(a, "n_frames", 1) != 1 or getattr(b, "n_frames", 1) != 1:
            raise ValueError("Only single-frame images supported")
        if a.size != b.size:
            raise ValueError(f"Image sizes differ: {a.size} vs {b.size}")
        if b.format != "PNG":
            raise ValueError("Output must be lossless PNG")
        if a.info.get("icc_profile") != b.info.get("icc_profile"):
            raise ValueError("ICC color profiles differ; appearance outside region may change")
        for key in ("gamma", "chromaticity", "srgb"):
            if a.info.get(key) != b.info.get(key):
                raise ValueError(f"Display color metadata differs: {key}")
        if a.getexif().get(274, 1) != b.getexif().get(274, 1):
            raise ValueError("Image orientation metadata differs")
        w, h = a.size
        original = np.asarray(a.convert("RGBA"))
        edited = np.asarray(b.convert("RGBA"))
    allowed = np.zeros((h, w), dtype=bool)
    for x0, y0, x1, y1 in rects:
        if not (0 <= x0 < x1 <= w and 0 <= y0 < y1 <= h):
            raise ValueError(f"Invalid rectangle: {[x0,y0,x1,y1]} for {w}x{h}")
        allowed[y0:y1, x0:x1] = True
    if mask:
        with Image.open(mask) as m:
            if m.size != (w,h):
                raise ValueError("Allowed mask dimensions differ")
            if m.mode not in {"1", "L"}:
                raise ValueError("Mask must be binary/grayscale")
            v = np.asarray(m.convert("L"))
            if not np.isin(v, [0, 255]).all():
                raise ValueError("Mask must contain only 0 and 255")
            allowed |= v == 255
    if not allowed.any():
        raise ValueError("Authorized region is empty")
    diff = np.any(original != edited, axis=2)
    total = int(diff.sum())
    out = int((diff & ~allowed).sum())
    ys, xs = np.nonzero(diff)
    bbox = [int(xs.min()), int(ys.min()), int(xs.max())+1, int(ys.max())+1] if total else None
    passed = out == 0 and (total > 0 or not require_change)
    return {"passed": passed, "size": [w,h], "authorized_pixels": int(allowed.sum()),
            "changed_pixels": total, "inside_changed": total-out, "outside_changed": out,
            "changed_bbox": bbox, "note": "Pixel equality is not a visual correctness check"}

def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("before", type=Path)
    p.add_argument("after", type=Path)
    p.add_argument("--rect", nargs=4, type=int, action="append", default=[])
    p.add_argument("--mask", type=Path)
    p.add_argument("--require-change", action="store_true")
    args = p.parse_args()
    try:
        if args.before.resolve() == args.after.resolve():
            raise ValueError("Input and output must be distinct files")
        result = inspect(args.before, args.after, args.rect, args.mask, args.require_change)
    except (ValueError, OSError) as e:
        result = {"passed": False, "error": str(e)}
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0 if result["passed"] else 1

if __name__ == "__main__":
    sys.exit(main())
