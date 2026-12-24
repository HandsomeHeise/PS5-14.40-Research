#!/usr/bin/env python3
"""Build the truncated/corrupt image corpus for probe 19.

Every file is a valid 128x128 image cut short (or with bytes flipped) so the
decoder has to deal with a partial frame. Sizes stay small so a truncation lands
inside the pixel data rather than the header.

Manifest goes to probes/images/manifest.json so the page does not hardcode names.
"""
from __future__ import annotations

import json
import random
import struct
from pathlib import Path

from PIL import Image

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "probes" / "images"

W = H = 128


def base_rgba() -> Image.Image:
    img = Image.new("RGBA", (W, H))
    px = img.load()
    for y in range(H):
        for x in range(W):
            r = (x * 2) & 0xFF
            g = (y * 2) & 0xFF
            b = ((x ^ y) * 2) & 0xFF
            # a transparent band so truncated rows are distinguishable
            a = 0 if (x // 16 + y // 16) % 7 == 0 else 255
            px[x, y] = (r, g, b, a)
    return img


def variants() -> list[tuple[str, bytes]]:
    base = base_rgba()
    rgb = base.convert("RGB")
    out: list[tuple[str, bytes]] = []

    def enc(img: Image.Image, fmt: str, name: str, **kw) -> None:
        buf = __import__("io").BytesIO()
        img.save(buf, fmt, **kw)
        out.append((name, buf.getvalue()))

    enc(base, "PNG", "png-alpha")
    enc(rgb, "PNG", "png-rgb")
    enc(rgb, "JPEG", "jpg", quality=88)
    enc(base.convert("P", palette=Image.Palette.ADAPTIVE, colors=32), "GIF", "gif")
    enc(rgb, "WEBP", "webp-lossy", quality=80)
    enc(base, "WEBP", "webp-lossless", lossless=True)
    enc(rgb, "BMP", "bmp")
    enc(base, "TIFF", "tiff")
    enc(base, "ICO", "ico", sizes=[(64, 64)])
    return out


def main() -> int:
    OUT.mkdir(parents=True, exist_ok=True)
    for old in OUT.glob("*"):
        if old.is_file():
            old.unlink()

    manifest = []
    rng = random.Random(0x1440)
    for name, data in variants():
        ext = name.split("-")[0]
        ext = {"jpg": "jpg", "gif": "gif", "bmp": "bmp", "tiff": "tiff",
               "ico": "ico", "webp": "webp", "png": "png"}[ext]
        n = len(data)

        # full file first: gives the control that the format decodes at all
        files = [("full", data)]

        for pct in (12, 25, 40, 55, 70, 85, 94):
            cut = max(1, int(n * pct / 100))
            files.append((f"t{pct:03d}", data[:cut]))

        # header plus a little, the classic partial-frame case
        files.append(("thead", data[:max(64, n // 50)]))

        # corrupt: flip bytes inside the second half, keeping length
        buf = bytearray(data)
        start = n // 2
        for i in range(start, min(n, start + 24)):
            buf[i] ^= 0xFF
        files.append(("flip", bytes(buf)))

        for tag, blob in files:
            fname = f"{name}-{tag}.{ext}"
            (OUT / fname).write_bytes(blob)
            manifest.append({"f": fname, "fmt": name, "tag": tag,
                             "bytes": len(blob), "orig": n})

    (OUT / "manifest.json").write_text(json.dumps(manifest, indent=1), encoding="utf-8")
    print(f"{len(manifest)} files, {sum(e['bytes'] for e in manifest)} bytes")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
