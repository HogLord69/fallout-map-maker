#!/usr/bin/env python3
"""
gamefiles.py - read single files out of a Fallout 2 (or a total conversion's) install folder, with nothing of the
FOC project's: loose files first, then the folder's .dat archives. For tools that are given away on their own
(tools/map_maker.py); inside the project use foclib.

    g = GameFolder(r"C:\\Games\\Fallout 2")
    g.read("color.pal")                       # bytes; KeyError if the install has no such file
    g.has("art\\\\intrface\\\\wrldmp00.frm")

Read-only: nothing here opens a file for writing.

A .dat is Fallout 2's DAT2: the last 8 bytes are <u32 tree size> <u32 file size>; the tree is <u32 count> then, an
entry, <u32 name length> <name> <u8 compressed> <u32 real size> <u32 packed size> <u32 offset>; compressed is zlib.
"""

from __future__ import annotations

import struct
import zlib
from pathlib import Path


def _norm(name: str) -> str:
    return name.replace("/", "\\").lower().lstrip("\\")


class Dat2:
    def __init__(self, path: Path):
        self.path = path
        self.entries: dict[str, tuple[int, int, int, int]] = {}
        size = path.stat().st_size
        with path.open("rb") as f:
            if size < 8:
                raise ValueError(f"{path.name}: too small to be a .dat")
            f.seek(size - 8)
            tree_size, total = struct.unpack("<II", f.read(8))
            if total != size or tree_size + 8 > size:
                raise ValueError(f"{path.name}: not a Fallout 2 .dat")
            f.seek(size - 8 - tree_size)
            blob = f.read(tree_size)
        (count,) = struct.unpack_from("<I", blob, 0)
        p = 4
        for _ in range(count):
            (n,) = struct.unpack_from("<I", blob, p)
            name = blob[p + 4:p + 4 + n].decode("cp1252", "replace")
            comp, real, packed, off = struct.unpack_from("<BIII", blob, p + 4 + n)
            p += 4 + n + 13
            self.entries[_norm(name)] = (comp, real, packed, off)

    def read(self, name: str) -> bytes:
        comp, real, packed, off = self.entries[_norm(name)]
        with self.path.open("rb") as f:
            f.seek(off)
            raw = f.read(packed)
        return zlib.decompress(raw) if comp else raw


class GameFolder:
    """An install folder: its loose files (in it and in its data folder), then its .dat archives, patches first."""

    def __init__(self, path: str | Path):
        self.path = Path(path)
        if not self.path.is_dir():
            raise FileNotFoundError(f"{self.path} is not a folder")
        self._dats: list[Dat2] | None = None

    def _archives(self) -> list[Dat2]:
        if self._dats is None:
            found = sorted(self.path.glob("*.dat"), key=lambda p: (not p.name.lower().startswith("patch"), p.name.lower()))
            self._dats = []
            for p in found:
                try:
                    self._dats.append(Dat2(p))
                except (ValueError, OSError, struct.error):
                    pass                      # another kind of .dat (Fallout 1's, a save): not ours to read
        return self._dats

    def _loose(self, name: str) -> Path | None:
        parts = _norm(name).split("\\")
        for root in (self.path / "data", self.path):
            here = root
            for part in parts:                # folder and file names in any letter case
                if not here.is_dir():
                    here = None
                    break
                match = next((c for c in here.iterdir() if c.name.lower() == part), None)
                if match is None:
                    here = None
                    break
                here = match
            if here is not None and here.is_file():
                return here
        return None

    def has(self, name: str) -> bool:
        return self._loose(name) is not None or any(_norm(name) in d.entries for d in self._archives())

    def read(self, name: str) -> bytes:
        loose = self._loose(name)
        if loose is not None:
            return loose.read_bytes()
        for d in self._archives():
            if _norm(name) in d.entries:
                return d.read(name)
        raise KeyError(f"{name} is not in {self.path}")


class Font:
    """One of the game's .aaf fonts, to draw the world map's place names."""

    def __init__(self, blob: bytes):
        if blob[:4] != b"AAFF":
            raise ValueError("not an AAF font")
        self.max_h, self.letter_sp, self.word_sp, self.line_sp = struct.unpack_from(">4H", blob, 4)
        self.glyphs = [struct.unpack_from(">HHI", blob, 12 + i * 8) for i in range(256)]
        self.data = blob[2060:]

    def width(self, s: str) -> int:
        return sum(self.glyphs[ord(c) & 0xFF][0] + self.letter_sp for c in s)

    def draw(self, img, s: str, x: int, y: int, colour) -> None:
        """Blend text into an HxWx3 float image; a glyph byte is a blend level 0..7."""
        import numpy as np
        pen = x
        H, W, _ = img.shape
        colour = np.asarray(colour, float)
        for ch in s:
            w, h, off = self.glyphs[ord(ch) & 0xFF]
            top = y + (self.max_h - h)        # glyphs sit on the bottom line
            for gy in range(h):
                ty = top + gy
                if not 0 <= ty < H:
                    continue
                for gx, a in enumerate(self.data[off + gy * w: off + (gy + 1) * w]):
                    tx = pen + gx
                    if a and 0 <= tx < W:
                        f = min(1.0, a / 7.0)
                        img[ty, tx] = img[ty, tx] * (1 - f) + colour * f
            pen += w + self.letter_sp


def frm_first_frame(blob: bytes):
    """(width, height, palette indices) of a .FRM's first frame."""
    import numpy as np
    w, h = struct.unpack_from(">HH", blob, 0x3E)
    return w, h, np.frombuffer(blob[0x3E + 12: 0x3E + 12 + w * h], np.uint8).reshape(h, w)
