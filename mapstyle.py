#!/usr/bin/env python3
"""
mapstyle.py - a world map painted in the style of Fallout: Sonora's, from any ground.

This is the painting itself, with nothing of FOC's in it (numpy, scipy and Pillow only): tools/paint_worldmap.py
paints FOC's own map with it, and tools/map_maker.py is a window over it that reads the ground from a picture.

    paint_map(z, acc, ...)     the ground painted, float RGB            (heights, or a hills mask and a water mask)
    quantise(img, palette)     that in a Fallout palette's colours 1..228, dithered
    sonora_rgb(read)           Sonora's own world map, from a reader of its game files, to set its art in
    tile_bytes(indices)        one 350x300 world map tile as the game's .FRM

Painted from the ground and noise: broken country as soft shaded relief in dark browns with rust in patches and
pale tops, lit from the north-west; plains as tan ground under pale dusty haze; draws and rivers as thin dark
lines; lakes; burns (scorched ground, a black pit with a lit lip and burning cracks); small meteor pits; towns as
ash-grey ground and small blocks along streets. With Sonora's map given, its own art is set into that instead: its
ruined towns cut out whole, its crater, its surface grain quilted over the ground, its sea, and the land's colours
taken to its own. Sonora's art is its authors'; none of it is in this file.
"""

from __future__ import annotations

import struct

import numpy as np
from PIL import Image
from scipy import ndimage as ndi

TILE_W, TILE_H = 350, 300
M_PER_PX = 162.0                      # the scale the shading is tuned to: metres a pixel
PALE_LIFT = 0.14                      # FOC's map: the pale of the plains this much brighter

# Sonora's pieces: (x, y, w, h) on its map
SONORA_BIG = (787, 578, 99, 146)      # its Phoenix
SONORA_MID = [(164, 932, 85, 76), (201, 861, 68, 65), (887, 647, 65, 92), (1071, 968, 65, 62), (276, 604, 68, 72)]
SONORA_SMALL = [(700, 1052, 40, 44), (398, 432, 40, 40), (1084, 978, 40, 40), (290, 612, 40, 40),
                (215, 872, 40, 40)]
SONORA_TINY = [(1094, 986, 20, 20), (712, 1064, 20, 20)]
SONORA_CRATER = (646, 614, 179, 146)


def palette_rgb(color_pal: bytes) -> np.ndarray:
    """A Fallout color.pal as 256 RGB rows (its 6-bit values times four)."""
    return np.array([[min(255, color_pal[i * 3 + j] * 4) for j in range(3)] for i in range(256)], np.uint8)


def sonora_rgb(read) -> np.ndarray:
    """Sonora's world map (its 24 tiles, four across) as RGB, its grid lines filled in from either side.
    `read(path)` gives a game file's bytes: color.pal and art\\intrface\\wrldmpNN.frm."""
    pal = palette_rgb(read("color.pal")).astype(float)
    tiles = []
    for t in range(24):
        b = read(f"art\\intrface\\wrldmp{t:02d}.frm")
        w, h = struct.unpack_from(">HH", b, 0x3E)
        tiles.append(np.frombuffer(b[0x3E + 12:0x3E + 12 + w * h], np.uint8).reshape(h, w))
    return sonora_from_picture(pal[np.vstack([np.hstack(tiles[i:i + 4]) for i in range(0, 24, 4)])])


def sonora_from_picture(a: np.ndarray) -> np.ndarray:
    """Sonora's world map as the painter takes it, from the map as a plain RGB picture (1800 x 1400, as its tiles
    show it): its grid lines filled in from either side."""
    a = np.asarray(a, float)
    h, w = a.shape[:2]
    out = a.copy()
    for x in range(0, w, 50):
        out[:, x] = (a[:, max(x - 1, 0)] + a[:, min(x + 1, w - 1)]) / 2
    for y in range(0, h, 50):
        out[y, :] = (out[max(y - 1, 0), :] + out[min(y + 1, h - 1), :]) / 2
    return out.astype(np.float32).astype(float)


def tile_bytes(idx: np.ndarray) -> bytes:
    """One world map tile (TILE_H x TILE_W palette indices) as the game's .FRM: one frame, one direction."""
    assert idx.shape == (TILE_H, TILE_W), idx.shape
    size = TILE_W * TILE_H
    # the fields of the game's own WRLDMP tiles: version 4, 1 fps, one frame, each direction set 149 down
    head = struct.pack(">IHHH", 4, 1, 0, 1) + struct.pack(">6h", *[0] * 6) + struct.pack(">6h", *[149] * 6)
    head += struct.pack(">6I", *[0] * 6) + struct.pack(">I", size + 12)
    return head + struct.pack(">HHIhh", TILE_W, TILE_H, size, 0, 0) + idx.astype(np.uint8).tobytes()


_drawn_blocks = ((140, 138, 132), (92, 90, 86), (24, 24, 23), (138, 112, 70))


def sonora_ground(src: np.ndarray) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Where Sonora's map is mountain, where it is flat ground (its towns and water left out of both), and where
    it is open water."""
    lum = src.mean(2)
    water = ndi.binary_dilation((ndi.gaussian_filter(src[..., 2] - src[..., 0], 4) > 4)
                                & (ndi.gaussian_filter(lum, 4) < 62), iterations=12)
    speck = np.abs(lum - ndi.median_filter(lum, 5))
    grey = np.abs(src[..., 0] - src[..., 2]) < 9             # a town's blocks are grey; a mountain's pale tops are not
    town = ndi.binary_dilation(ndi.gaussian_filter(((speck > 30) & grey).astype(float), 3) > 0.10, iterations=12)
    soft = ndi.gaussian_filter(lum, 2)
    rough = ndi.gaussian_filter(np.sqrt(np.maximum(ndi.uniform_filter(soft ** 2, 21)
                                                   - ndi.uniform_filter(soft, 21) ** 2, 0)), 6)
    brown = ndi.gaussian_filter(src[..., 0] - src[..., 2], 8)
    big = ndi.gaussian_filter(lum, 12)
    bad = water | town
    mount = (rough > 11) & (brown > 3) & ~bad
    pale = (rough < 7.5) & (big > 112) & ~bad
    plain = (rough < 9) & (big > 62) & (big < 105) & ~bad
    plain &= ~(ndi.binary_dilation(big < 34, iterations=6) & (rough < 12))       # not its crater's soot
    sea = ndi.binary_erosion((ndi.gaussian_filter(src[..., 2] - src[..., 0], 4) > 6)
                             & (ndi.gaussian_filter(lum, 4) < 55), iterations=14)
    return mount, plain | pale, sea


def hillshade(z: np.ndarray, exag: float, az_deg=315.0, alt_deg=45.0) -> np.ndarray:
    gy, gx = np.gradient(z, M_PER_PX)
    gx, gy = gx * exag, gy * exag
    az, alt = np.radians(az_deg), np.radians(alt_deg)
    # unit vector toward the light; image x grows east, y grows south
    lx, ly, lz = np.sin(az) * np.cos(alt), -np.cos(az) * np.cos(alt), np.sin(alt)
    n = np.sqrt(gx * gx + gy * gy + 1)
    return (-gx * lx - gy * ly + lz) / n


def flow_accumulation(z: np.ndarray) -> np.ndarray:
    """D8: every cell drains to its lowest lower neighbour; count upstream cells."""
    h, w = z.shape
    zp = np.pad(z, 1, mode="edge")
    best = np.zeros_like(z)
    rec = np.full(z.shape, -1, np.int64)
    for dy in (-1, 0, 1):
        for dx in (-1, 0, 1):
            if dy == dx == 0:
                continue
            drop = (z - zp[1 + dy:1 + dy + h, 1 + dx:1 + dx + w]) / np.hypot(dy, dx)
            better = drop > best
            best[better] = drop[better]
            ny = np.clip(np.arange(h)[:, None] + dy, 0, h - 1)
            nx = np.clip(np.arange(w)[None, :] + dx, 0, w - 1)
            rec[better] = (ny * w + nx)[better]
    order = np.argsort(-z, axis=None).tolist()
    acc = [1.0] * (h * w)
    recf = rec.ravel().tolist()
    for i in order:                       # high to low
        r = recf[i]
        if r >= 0:
            acc[r] += acc[i]
    return np.array(acc).reshape(h, w)


def smoothstep(a, b, x):
    t = np.clip((x - a) / (b - a), 0, 1)
    return t * t * (3 - 2 * t)


def ramp(t, stops):
    """Colours along a ramp: stops [(t, (r, g, b))], t rising."""
    ts = np.array([s[0] for s in stops])
    cs = np.array([s[1] for s in stops], float)
    return np.stack([np.interp(t, ts, cs[:, c]) for c in range(3)], -1)


def mix(a, b, w):
    return a * (1 - w[..., None]) + b * w[..., None]


def drawn_town(img: np.ndarray, rng, x: int, y: int, r: int, dens: float = 0.75) -> None:
    """A town drawn, not Sonora's: ash-grey ground and small blocks along a street grid, ragged and longer one way
    than the other. For a map with none of Sonora's art in it."""
    H, W = img.shape[:2]
    x0, x1, y0, y1 = max(x - 2 * r, 0), min(x + 2 * r, W), max(y - 2 * r, 0), min(y + 2 * r, H)
    if x1 <= x0 or y1 <= y0:
        return
    sub = img[y0:y1, x0:x1]
    gy, gx = np.mgrid[y0:y1, x0:x1]
    wob = ndi.gaussian_filter(rng.standard_normal(sub.shape[:2]), max(r / 6, 2.5))
    wob /= max(np.abs(wob).max(), 1e-9)
    ang, squash = rng.uniform(0, np.pi), rng.uniform(0.7, 1.0)
    u = (gx - x) * np.cos(ang) + (gy - y) * np.sin(ang)
    v = -(gx - x) * np.sin(ang) + (gy - y) * np.cos(ang)
    a = np.clip(1.15 - np.hypot(u, v / squash) / r * (1 + 0.6 * wob), 0, 1)
    grey = sub.mean(2, keepdims=True) * 0.30 + np.array([30.0, 29, 27])
    sub[:] = mix(sub, grey, np.clip(1.5 * a, 0, 0.88))
    pitch = 4
    for by in range(y0 - y0 % pitch, y1 - 3, pitch):
        for bx in range(x0 - x0 % pitch, x1 - 3, pitch):
            if by < y0 or bx < x0:
                continue
            if rng.random() > np.clip(1.25 * a[by - y0, bx - x0], 0, 1) ** 0.9 * dens:
                continue
            bw, bh = rng.integers(2, 4), rng.integers(2, 4)
            k = rng.random()
            img[by:by + bh, bx:bx + bw] = _drawn_blocks[0 if k < 0.22 else 1 if k < 0.66 else 2 if k < 0.95 else 3]
            img[by + bh:by + bh + 1, bx + 1:bx + bw + 1] *= 0.45       # its shadow, away from the light
            img[by + 1:by + bh + 1, bx + bw:bx + bw + 1] *= 0.45


def paint_map(z: np.ndarray, acc: np.ndarray | None = None, *, seed: int = 11, hills: np.ndarray | None = None,
              water: np.ndarray | None = None, towns=(), burns=(), pits=(), pale_lift: float = PALE_LIFT,
              sonora_src: np.ndarray | None = None, grid: bool = True, sea: bool = False, tones: float = 0.0,
              late_lift: float = 0.0) -> np.ndarray:
    """Any ground painted in this style, as float RGB the size of `z`.

    z        heights in metres, M_PER_PX a pixel
    acc      its flow accumulation, for the draws and rivers; None for none
    hills    0 (plain) .. 1 (broken country), where the relief of `z` should not decide it
    water    where the water is; None finds what lies dead level in `z`
    towns    (x, y, size) in the order they are painted; burns (x, y, the pit's radius, burning cracks, Sonora's
             crater set there and not a drawn one, that crater flipped); pits (x, y) of small meteor craters
    sonora_src  Sonora's world map (sonora_rgb): its art is set in (its grain, its towns, its crater); with
             None the towns and burns are drawn
    sea      (with sonora_src) the water is Sonora's sea: its dark water, pale green shallows along a soft shore
    tones    (with sonora_src) how far the land's colours are taken to Sonora's own, 0..1: each colour's spread over
             the land matched to its spread over Sonora's land
    late_lift  the pale ground lifted after that, as pale_lift does before it
    """
    rng = np.random.default_rng(seed)
    H, W = z.shape
    sonora = sonora_src is not None

    def fbm(octaves):
        """Blurred white noise summed, one (blur sigma px, weight) an octave, scaled to -1..1."""
        out = np.zeros((H, W))
        for sigma, wgt in octaves:
            n = ndi.gaussian_filter(rng.standard_normal((H, W)), sigma, mode="wrap")
            out += wgt * n / n.std()
        return out / np.abs(out).max()

    # where the country is broken
    if hills is None:
        zs = ndi.gaussian_filter(z, 1.0)
        relief = ndi.maximum_filter(zs, 7) - ndi.minimum_filter(zs, 7)
        rough = ndi.gaussian_filter(ndi.maximum_filter(relief, 7), 5)
        m = smoothstep(11.0, 30.0, rough)                     # 0 plain .. 1 broken country
    else:
        m = np.clip(np.asarray(hills, float), 0, 1)

    # the light: real relief, soft, with body to it
    m2 = np.clip(ndi.gaussian_filter(m, 5), 0, 1) ** 0.85     # the breaks rise out of the plain, no hard edge
    lumps = fbm([(9, 1.0), (4, 0.6), (18, 0.7), (2, 0.25)])
    body = z + lumps * (8.0 + 30.0 * m2)                      # metres: the breaks drawn as rounded hills
    flat = np.sin(np.radians(45.0))
    fine = hillshade(ndi.gaussian_filter(body, 1.1), exag=6.0) - flat
    broad = hillshade(ndi.gaussian_filter(body, 4.5), exag=16.0) - flat
    shade = 0.55 * fine + 0.45 * broad

    # rock: dark browns, rust in patches, pale tops
    t = np.clip(0.40 + (0.9 + 0.9 * m2) * shade, 0, 1)
    rock = ramp(t, [(0.00, (8, 7, 7)), (0.20, (28, 23, 20)), (0.40, (54, 45, 37)), (0.55, (80, 66, 52)),
                    (0.70, (110, 92, 76)), (0.84, (148, 136, 126)), (1.00, (208, 203, 198))])
    rust = smoothstep(0.45, 0.85, fbm([(26, 1.0), (9, 0.5)]) * 0.5 + 0.5)
    mid = np.exp(-((t - 0.52) / 0.18) ** 2)
    rock = rock * (1 + (rust * mid)[..., None] * np.array([0.34, 0.02, -0.24]))

    # the dusty plain: tan ground under pale haze
    cloud = smoothstep(0.2, 0.85, fbm([(110, 1.0), (45, 0.8), (16, 0.4), (6, 0.2)]) * 0.5 + 0.5)
    wide = ndi.gaussian_filter(1 - m, 30)                     # the middle of a wide basin is the palest
    pale = np.clip(0.05 + 0.72 * cloud + 0.30 * smoothstep(0.6, 1.0, wide), 0, 1)
    plain = ramp(pale, [(0.0, (70, 60, 51)), (0.3, (96, 84, 73)), (0.6, (124, 114, 107)),
                        (0.85, (140, 135, 131)), (1.0, (154, 151, 148))])
    plain *= np.clip(1 + 1.25 * shade, 0.62, 1.28)[..., None]

    img = mix(plain, rock, m2)

    # draws and rivers: thin dark lines
    if acc is not None:
        bed = smoothstep(np.log(2500), np.log(40000), np.log(acc))
        bed = ndi.gaussian_filter(bed, 0.6) * (0.45 + 0.4 * m)
        img = mix(img, np.broadcast_to(np.array([22.0, 22, 24]), img.shape), np.clip(bed, 0, 0.8))

    # lakes: dead level in the elevation
    if water is None:
        level = (ndi.maximum_filter(z, 3) - ndi.minimum_filter(z, 3)) < 0.02
        level = ndi.binary_opening(level, np.ones((3, 3)))
        lab, n = ndi.label(level)
        sizes = ndi.sum(level, lab, range(1, n + 1))
        lakes = ndi.binary_closing(np.isin(lab, 1 + np.nonzero(sizes >= 60)[0]), np.ones((3, 3)))
        print(f"lakes: {ndi.label(lakes)[1]} bodies, {int(lakes.sum())} px")
    else:
        lakes = np.asarray(water, bool)
    inner = ndi.gaussian_filter(lakes.astype(float), 1.0)
    shore = np.clip(ndi.gaussian_filter(ndi.binary_dilation(lakes, iterations=3).astype(float), 1.2) - inner, 0, 1)
    deep = ndi.gaussian_filter(ndi.binary_erosion(lakes, iterations=2).astype(float), 1.0)
    water = mix(np.broadcast_to(np.array([34.0, 50, 48]), img.shape),
                np.broadcast_to(np.array([22.0, 24, 44]), img.shape), deep)
    water = water * (1 + 0.10 * fbm([(3, 1.0)]))[..., None]
    img = mix(img, np.broadcast_to(np.array([150.0, 144, 136]), img.shape), 0.45 * shore)
    img = mix(img, water, np.clip(inner * 1.4, 0, 1))

    wet = np.clip(1.5 * ndi.gaussian_filter(lakes.astype(float), 1.5), 0, 1)     # no town stands in the water
    if not sonora:
        dry = img.copy()
        for x, y, r in towns:
            drawn_town(img, rng, int(x), int(y), int(r))
        img = mix(img, dry, wet)

    # the lesser burns, drawn: scorched ground, soot, embers
    yy, xx = np.mgrid[0:H, 0:W]
    for cx, cy, cr, embers, sonoras, _flipped in burns:
        if sonoras and sonora:
            continue
        d = np.hypot(xx - cx, yy - cy) / cr
        if not (d < 3.4).any():
            continue
        smoke = np.clip(1.12 - d / 3.2 * (1 + 0.6 * fbm([(16, 1.0), (6, 0.45)])), 0, 1) ** 1.2   # scorched ground
        img = mix(img, img * 0.36 + np.array([9.0, 8, 8]), 0.88 * smoke)
        soot = np.clip(1.6 - 1.25 * d * (1 + 0.45 * fbm([(7, 1.0), (2.5, 0.5)])), 0, 1)          # the pit: black
        img = mix(img, img * 0.14 + np.array([7.0, 6, 6]), np.clip(soot, 0, 0.96))
        rim = np.exp(-((d - 0.62) / 0.07) ** 2) * (soot > 0.3)                                   # its lip, lit
        img = mix(img, img * 1.7 + 8, 0.4 * rim)
        for _ in range(embers):                                                                  # burning cracks
            a, r = rng.uniform(0, 2 * np.pi), cr * 0.55 * np.sqrt(rng.uniform())
            ex, ey = cx + r * np.cos(a), cy + r * np.sin(a)
            da = rng.uniform(0, 2 * np.pi)
            for k in range(rng.integers(2, 6)):
                px, py = int(ex + k * np.cos(da)), int(ey + k * np.sin(da))
                if 0 <= px < W and 0 <= py < H:
                    img[py, px] = (214, 104, 36) if rng.random() < 0.55 else (150, 52, 20)

    # the meteor crater: a small pit lit from the north-west (its far wall bright, its near wall dark), a raised
    # lip, pale thrown earth round it
    keep_clear = wet.copy()                                   # and no town of Sonora's is set on it, or in water
    for cx, cy in pits:
        R = 5.0
        dx, dy = xx - cx, yy - cy
        d = np.hypot(dx, dy)
        toward = (dx + dy) / (np.sqrt(2) * np.maximum(d, 1e-6))        # +1 away from the light (south-east)
        thrown = np.clip(1.25 - d / 13.0, 0, 1) ** 0.7                 # bare pale earth: no town stands on it
        earth = np.broadcast_to(np.array([138.0, 128, 118]), img.shape) * (1 - 0.12 * toward)[..., None]
        img = mix(img, earth, np.clip(1.15 * thrown, 0, 0.94))
        lip = np.exp(-((d - R - 0.6) / 1.0) ** 2)
        img = mix(img, img * (1 - 0.55 * toward)[..., None], 0.9 * lip)
        bowl = np.clip((R - d) / 1.2, 0, 1)
        wall = np.clip(d / R, 0, 1)
        floor = np.broadcast_to(np.array([74.0, 66, 58]), img.shape) * (1 + 0.95 * toward * wall)[..., None]
        img = mix(img, floor, bowl)
        keep_clear = np.maximum(keep_clear, np.clip(1.6 - d / 11.0, 0, 1))

    img *= (1 + rng.normal(0, 0.035, (H, W)))[..., None]      # grain of its own under Sonora's
    img *= (1 + pale_lift * smoothstep(80.0, 130.0, img.mean(2)) * (1 - m2))[..., None]

    def with_grid(im):
        """Sonora's grid: thin, blue, every 50."""
        if grid:
            blue = np.array([46.0, 70, 104])
            for x in range(0, W, 50):
                im[:, x] = im[:, x] * 0.58 + blue * 0.42
            for y in range(0, H, 50):
                im[y, :] = im[y, :] * 0.58 + blue * 0.42
        return im

    if not sonora:
        return with_grid(img)

    # ---------------------------------------------------------------- Sonora's art set into it
    src = sonora_src
    mount_ok, flat_ok, sea_ok = sonora_ground(src)
    rng = np.random.default_rng(5)

    def quilt(tex, ok, patch, step, need=0.9):
        """A field of tex: patches from where `ok` holds, feathered over their overlap."""
        frac = ndi.uniform_filter(ok.astype(np.float32), patch, mode="constant")
        half = patch // 2
        cy, cx = np.nonzero(frac[half:tex.shape[0] - half, half:tex.shape[1] - half] >= need)
        tops = np.stack([cy, cx], 1)
        ov = patch - step
        r1 = np.ones(patch)
        r1[:ov] = 0.5 - 0.5 * np.cos(np.pi * (np.arange(ov) + 0.5) / ov)
        r1[-ov:] = r1[:ov][::-1]
        win = np.outer(r1, r1)[..., None] + 1e-4
        acc2 = np.zeros((H + patch, W + patch, 3))
        ws = np.zeros((H + patch, W + patch, 1))
        for y in range(0, H, step):
            for x in range(0, W, step):
                ty, tx = tops[rng.integers(len(tops))]
                acc2[y:y + patch, x:x + patch] += tex[ty:ty + patch, tx:tx + patch] * win
                ws[y:y + patch, x:x + patch] += win
        return (acc2 / np.maximum(ws, 1e-6))[:H, :W]

    # its grain: what is finer than the broad light, over FOC's own shapes
    fine_tex = src - ndi.gaussian_filter(src, (3.5, 3.5, 0))
    rock_tex = quilt(fine_tex, mount_ok, 56, 38)
    flat_tex = quilt(fine_tex, flat_ok, 56, 38)
    img = img + mix(flat_tex * 0.8, rock_tex * 1.15, m2)

    def piece(box, flipx=False, flipy=False):
        x, y, w, h = box
        p = src[y:y + h, x:x + w]
        if flipx:
            p = p[:, ::-1]
        if flipy:
            p = p[::-1]
        return p

    def paste(p, cx, cy, feather=11.0, ground=0.5):
        """A piece set down with its middle at (cx, cy): whole in the middle, its edge ragged and soft. It keeps
        everything fine in it (its blocks, its rubble); its broad tone goes `ground` of the way to the ground it
        is set on, so it lies in FOC's map and not on it."""
        h, w = p.shape[:2]
        x0, y0 = int(cx - w // 2), int(cy - h // 2)
        gy, gx = np.mgrid[0:h, 0:w]
        wob = ndi.gaussian_filter(rng.standard_normal((h, w)), max(min(h, w) / 9, 2.0))
        wob /= max(np.abs(wob).max(), 1e-9)
        d = np.hypot((gx - w / 2) / (w / 2), (gy - h / 2) / (h / 2)) * (1 + 0.22 * wob)
        a = np.clip((1.0 - d) * min(h, w) / 2 / feather, 0, 1)
        sx0, sy0 = max(-x0, 0), max(-y0, 0)
        sx1, sy1 = min(w, W - x0), min(h, H - y0)
        if sx1 <= sx0 or sy1 <= sy0:
            return
        a = a[sy0:sy1, sx0:sx1] * (1 - keep_clear[y0 + sy0:y0 + sy1, x0 + sx0:x0 + sx1])
        under = img[y0 + sy0:y0 + sy1, x0 + sx0:x0 + sx1]
        p = p[sy0:sy1, sx0:sx1]
        p_low, u_low = ndi.gaussian_filter(p, (9, 9, 0)), ndi.gaussian_filter(under, (9, 9, 0))
        set_in = (1 - ground) * p_low + ground * u_low * 0.82 + (p - p_low)
        img[y0 + sy0:y0 + sy1, x0 + sx0:x0 + sx1] = mix(under, set_in, a)

    def flip():
        return bool(rng.integers(2))

    def town(cx, cy, r):
        if r >= 50:                                           # a city: Sonora's Phoenix, its other towns round it
            k = len(SONORA_MID)
            start = rng.uniform(0, 2 * np.pi)
            for j, i in enumerate(rng.permutation(k)):
                ang = start + 2 * np.pi * j / k
                paste(piece(SONORA_MID[i], flip(), flip()), cx + 0.72 * r * np.cos(ang), cy + 0.72 * r * np.sin(ang))
            paste(piece(SONORA_BIG, flip(), flip()), cx, cy)
        elif r >= 28:
            i, j = rng.permutation(len(SONORA_MID))[:2]
            ang = rng.uniform(0, 2 * np.pi)
            paste(piece(SONORA_MID[j], flip(), flip()), cx + 0.6 * r * np.cos(ang), cy + 0.6 * r * np.sin(ang))
            paste(piece(SONORA_MID[i], flip(), flip()), cx - 0.3 * r * np.cos(ang), cy - 0.3 * r * np.sin(ang))
        elif r >= 17:
            paste(piece(SONORA_MID[rng.integers(len(SONORA_MID))], flip(), flip()), cx, cy)
        elif r >= 7:
            paste(piece(SONORA_SMALL[rng.integers(len(SONORA_SMALL))], flip(), flip()), cx, cy, feather=8.0)
        else:
            paste(piece(SONORA_TINY[rng.integers(len(SONORA_TINY))], flip(), flip()), cx, cy, feather=5.0)

    for x, y, r in towns:
        town(x, y, r)
    for cx, cy, _cr, _embers, sonoras, flipped in burns:
        if sonoras:
            paste(piece(SONORA_CRATER, flipped, False), cx, cy, feather=26.0, ground=0.2)

    if tones > 0:                                             # the land's colours taken to Sonora's
        dry, theirs = ~lakes, ~ndi.binary_dilation(sea_ok, iterations=20)
        q = np.linspace(0, 1, 257)
        if dry.any():
            for c in range(3):
                ours_q, their_q = np.quantile(img[..., c][dry], q), np.quantile(src[..., c][theirs], q)
                ours_q = np.maximum.accumulate(ours_q + np.arange(257) * 1e-6)
                img[..., c] = img[..., c] * (1 - tones) + np.interp(img[..., c], ours_q, their_q) * tones
    if late_lift > 0:
        img *= (1 + late_lift * smoothstep(80.0, 130.0, img.mean(2)) * (1 - m2))[..., None]
    if sea and lakes.any():                                   # Sonora's sea: dark water, green shallows, a soft shore
        deep_in = ndi.distance_transform_edt(lakes)
        # Sonora's sea colour, a little darker far from land, with the fine grain of its water
        far = smoothstep(20.0, 160.0, deep_in)
        water_tex = mix(np.broadcast_to(np.array([27.0, 31, 47]), img.shape),
                        np.broadcast_to(np.array([21.0, 24, 40]), img.shape), far)
        if sea_ok.sum() > 4000:
            water_tex = water_tex + quilt(src - ndi.gaussian_filter(src, (5, 5, 0)), sea_ok, 48, 32)
        shallows = np.exp(-deep_in / 10.0) * lakes
        sea_img = mix(water_tex, np.broadcast_to(np.array([62.0, 88, 84]), img.shape), 0.8 * shallows ** 1.3)
        surf = np.exp(-((deep_in - 1.0) / 1.3) ** 2) * lakes
        sea_img = mix(sea_img, np.broadcast_to(np.array([126.0, 134, 124]), img.shape), 0.4 * surf)
        img = mix(img, sea_img, np.clip(ndi.gaussian_filter(lakes.astype(float), 1.3) * 1.25 - 0.12, 0, 1))
    return with_grid(img)


def quantise(img: np.ndarray, pal: np.ndarray) -> np.ndarray:
    """The picture in the game's colours 1..228, dithered (Floyd-Steinberg, as Sonora's map is)."""
    use = pal.astype(np.uint8).copy()
    use[0] = use[1]
    use[229:] = use[1]
    pim = Image.new("P", (1, 1))
    pim.putpalette(use.reshape(-1).tolist())
    q = np.asarray(Image.fromarray(np.clip(img, 0, 255).astype(np.uint8))
                   .quantize(palette=pim, dither=Image.FLOYDSTEINBERG))
    return np.where((q == 0) | (q >= 229), 1, q).astype(np.uint8)
