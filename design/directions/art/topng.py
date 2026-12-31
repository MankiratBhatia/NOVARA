"""Turns the renderer's light values into a PNG with transparency."""

import struct
import sys
import zlib
from pathlib import Path

import numpy as np


def write(path, a):
    h, w, _ = a.shape
    raw = np.concatenate([np.zeros((h, 1), np.uint8), a.reshape(h, -1)], 1).tobytes()

    def chunk(t, d):
        return struct.pack(">I", len(d)) + t + d + struct.pack(">I", zlib.crc32(t + d))

    Path(path).write_bytes(
        b"\x89PNG\r\n\x1a\n"
        + chunk(b"IHDR", struct.pack(">IIBBBBB", w, h, 8, 6, 0, 0, 0))
        + chunk(b"IDAT", zlib.compress(raw, 6))
        + chunk(b"IEND", b"")
    )


def load(raw, w, h):
    a = np.fromfile(raw, np.float32).reshape(h, w, 4)
    al = np.clip(a[..., 3:], 0, 1)
    c = np.where(al > 1e-4, a[..., :3] / np.maximum(al, 1e-4), 0) * 0.86
    c = np.clip((c * (2.51 * c + 0.03)) / (c * (2.43 * c + 0.59) + 0.14), 0, 1) ** (1 / 2.2)
    return (np.concatenate([c, al], -1) * 255 + 0.5).astype(np.uint8)


if __name__ == "__main__":
    write(sys.argv[4], load(sys.argv[1], int(sys.argv[2]), int(sys.argv[3])))
