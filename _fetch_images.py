#!/usr/bin/env python3
"""_tmp/batchN.json 의 URL 을 내려받아 검사하고 assets/ 에 800px JPEG 로 저장한다.

    python3 _fetch_images.py _tmp/batch1.json
"""
import json
import pathlib
import subprocess
import sys

from PIL import Image

ROOT = pathlib.Path(__file__).resolve().parent
RAW = ROOT / "_tmp" / "raw"
ASSETS = ROOT / "assets"
MAXW = 800
UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/120.0 Safari/537.36")


def download(url, dest):
    subprocess.run(["curl", "-sL", "-m", "45", "-A", UA, "-o", str(dest), url], check=False)


def main(path):
    RAW.mkdir(parents=True, exist_ok=True)
    ASSETS.mkdir(parents=True, exist_ok=True)
    items = json.loads(pathlib.Path(path).read_text(encoding="utf-8"))
    ok, bad = [], []
    for name, url in items:
        raw = RAW / (name + ".orig")
        download(url, raw)
        try:
            im = Image.open(raw)
            im.load()
        except Exception as exc:
            bad.append((name, "not image: %s" % exc))
            raw.unlink(missing_ok=True)
            continue
        w, h = im.size
        if w < 260 or h < 260:
            bad.append((name, "too small %dx%d" % (w, h)))
            raw.unlink(missing_ok=True)
            continue
        im = im.convert("RGB")
        if im.width > MAXW:
            nh = round(im.height * MAXW / im.width)
            im = im.resize((MAXW, nh), Image.LANCZOS)
        out = ASSETS / (name + ".jpg")
        im.save(out, "JPEG", quality=86, optimize=True, progressive=True)
        ok.append((name, "%dx%d -> %dx%d %.0fKB" % (w, h, im.width, im.height, out.stat().st_size / 1024)))
    for n, s in ok:
        print("OK  ", n, s)
    for n, s in bad:
        print("FAIL", n, s)
    print("saved %d / %d" % (len(ok), len(items)))


if __name__ == "__main__":
    main(sys.argv[1])
