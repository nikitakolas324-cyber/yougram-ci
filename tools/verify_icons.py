#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Проверка appicons: квадрат >=432, foreground в безопасной зоне, монохром белый."""
import json
import os
import sys

from PIL import Image

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
APP = os.path.join(ROOT, "TMessagesProj", "appicons")
MIN_SIDE = 432
SAFE = 0.80
def frac(img):
    g = img.convert("LA").resize((64, 64))
    px = list(g.getdata())
    o = [i for i, v in enumerate(px) if v[1] > 16]
    if not o:
        return 0.0
    ys = [i // 64 for i in o]
    xs = [i % 64 for i in o]
    return max(max(xs) - min(xs) + 1, max(ys) - min(ys) + 1) / 64.0


def layers(id_dir):
    for kind in ("background", "foreground", "monochrome"):
        for ext in ("png", "webp", "svg"):
            p = os.path.join(id_dir, "ic_launcher_%s.%s" % (kind, ext))
            if os.path.isfile(p):
                yield kind, p

def main():
    path = os.path.join(APP, "icons.json")
    spec = json.load(open(path))["icons"]
    bad = []
    n = 0
    for e in spec:
        if e.get("assetsOnly"):
            continue
        owner = (e.get("author") or "exteragram").lower()
        if any((e.get(k) or "").startswith("@") for k in ("background", "foreground")):
            continue
        d = os.path.join(APP, owner, e["id"])
        found = dict(layers(d))
        if "background" not in found or "foreground" not in found:
            bad.append("%s: нет слоёв" % e["id"])
            continue
        n += 1
        for kind, p in found.items():
            if p.endswith("svg"):
                continue
            im = Image.open(p)
            w, h = im.size
            if w != h or w < MIN_SIDE:
                bad.append("%s/%s: %dx%d (нужен квадрат >=%d)" % (e["id"], kind, w, h, MIN_SIDE))
        fg = found.get("foreground")
        if fg and not fg.endswith("svg") and frac(Image.open(fg).convert("RGBA")) > SAFE:
            bad.append("%s: foreground вне безопасной зоны (%.2f)" % (e["id"], frac(Image.open(fg))))
        mo = found.get("monochrome")
        if mo and not mo.endswith("svg"):
            rgb = Image.open(mo).convert("RGB").resize((16, 16))
            px = [p for p in rgb.getdata()]
            colored = [p for p in px if max(p) - min(p) > 24]
            if len(colored) > len(px) * 0.10:
                bad.append("%s: monochrome цветной" % e["id"])
    print("иконок проверено: %d" % n)
    for b in bad:
        print("  FAIL", b)
    sys.exit(1 if bad else 0)


if __name__ == "__main__":
    main()
