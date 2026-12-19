#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Режет скриншот-сетку иконок на мастера для appicons/.

    python3 tools/gen_icons.py СКРИН.png DIR [--thr 40] [--keep 0.25]

Фон сетки берётся из углов изображения, границы ячеек — по полосам, где доля
пикселей, отличных от фона, выше порога (горизонтальные — по всем строкам,
вертикальные — в пределах каждой строки). Каждая карточка обрезается до квадрата,
слегка увеличивается (скруглённые углы источника уходят за кадр) и масштабируется
до 1024 с мягким шарпом. Результат: DIR/icon_NN.png + DIR/cuts.json.
"""
import argparse
import json
import os
import sys

from PIL import Image, ImageFilter, ImageOps

SIDE = 1024


def background(im):
    px = im.convert("RGB").load()
    w, h = im.size
    pts = [px[0, 0], px[w - 1, 0], px[0, h - 1], px[w - 1, h - 1]]
    return [sum(c[i] for c in pts) // len(pts) for i in range(3)]


def profile(im, bg, thr, axis, box=None):
    """доля «не фона» вдоль оси: 'y' -> по строкам, 'x' -> по колонкам"""
    x0, y0, x1, y1 = box if box else (0, 0, im.size[0] - 1, im.size[1] - 1)
    crop = im.convert("RGB").crop((x0, y0, x1 + 1, y1 + 1))
    w, h = crop.size
    d = [abs(p[0] - bg[0]) + abs(p[1] - bg[1]) + abs(p[2] - bg[2]) for p in crop.getdata()]
    n = w if axis == "y" else h
    out = []
    for i in range(h if axis == "y" else w):
        seg = d[i * w:(i + 1) * w] if axis == "y" else d[i::w]
        out.append(sum(1 for v in seg if v > thr) / float(n))
    return out


def bands(frac, keep):
    out, start = [], None
    for i, v in enumerate(frac):
        if v >= keep and start is None:
            start = i
        elif v < keep and start is not None:
            out.append((start, i - 1))
            start = None
    if start is not None:
        out.append((start, len(frac) - 1))
    return out


def merge(iv, gap=8, minsize=40):
    out = []
    for a, b in iv:
        if out and a - out[-1][1] <= gap:
            out[-1] = (out[-1][0], b)
        else:
            out.append((a, b))
    return [x for x in out if x[1] - x[0] > minsize]


def cut(im, box, zoom=1.07):
    x0, y0, x1, y1 = box
    s = max(x1 - x0, y1 - y0) + 8
    cx, cy = (x0 + x1) // 2, (y0 + y1) // 2
    a = max(0, cx - s // 2)
    b = max(0, cy - s // 2)
    t = im.convert("RGB").crop((a, b, min(a + s, im.size[0]), min(b + s, im.size[1])))
    t = t.resize((SIDE, SIDE), Image.LANCZOS)
    if zoom != 1.0:
        n = int(SIDE * zoom)
        t = t.resize((n, n), Image.LANCZOS)
        o = (n - SIDE) // 2
        t = t.crop((o, o, o + SIDE, o + SIDE))
    return t.filter(ImageFilter.UnsharpMask(radius=1.4, percent=45, threshold=2))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("sheet")
    ap.add_argument("out")
    ap.add_argument("--thr", type=int, default=40)
    ap.add_argument("--keep", type=float, default=0.25)
    a = ap.parse_args()

    im = Image.open(a.sheet)
    bg = background(im)
    rows = merge(bands(profile(im, bg, a.thr, "y"), a.keep))
    if not rows:
        sys.exit("строк- ячеек не найдено (фон %s)" % bg)
    cols = merge(bands(profile(im, bg, a.thr, "x"), a.keep), 1)
    cells = [(x, y) for y in rows for x in cols]
    if len(cells) < len(rows):
        cells = []
        for y in rows:
            c = merge(bands(profile(im, bg, a.thr, "x", box=(0, y[0], im.size[0] - 1, y[1])), a.keep), 1)
            cells += [(x, y) for x in c]

    os.makedirs(a.out, exist_ok=True)
    spec, i = [], 0
    for (xs, ys) in cells:
        i += 1
        box = (xs[0] + 4, ys[0] + 4, xs[1] - 4, ys[1] - 4)
        name = "icon_%02d" % i
        cut(im, box).save(os.path.join(a.out, name + ".png"))
        spec.append({"id": name, "box": list(box)})
    with open(os.path.join(a.out, "cuts.json"), "w", encoding="utf-8") as f:
        json.dump({"rows": len(rows), "cells": len(cells), "bg": bg, "items": spec},
                  f, ensure_ascii=False, indent=1)
    print("строк %d, ячеек %d, фон %s -> %s" % (len(rows), len(cells), bg, a.out))


if __name__ == "__main__":
    main()
