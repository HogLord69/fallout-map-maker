#!/usr/bin/env python3
"""
map_maker.py - Fallout Map Maker: a window that turns a picture of a map into a Fallout-style world map, painted
the way FOC's own worldmap is (tools/mapstyle.py paint_map).

    python tools/map_maker.py                                   # the window
    python tools/map_maker.py --picture MAP.png --out OUT.png   # no window: paint one picture with the defaults
                              [--project FILE.json] [--tiles DIR] [--circles] [--fallout2 DIR] [--sonora DIR]

It stands on its own: this file, mapstyle.py and gamefiles.py, with numpy, scipy and Pillow, and no game files of
anyone's in them. tools/map_maker_repo.py makes the folder that is given away from these three.

A picture has no heights in it, so the ground is read from the picture itself: blue is water, and the share of the
land you ask for becomes hills, taken from where the picture is rougher, darker or lighter (your choice). The hills
follow the picture's own detail. Towns, craters, burns, meteor pits and the game's place circles are set by clicking.

With no game on the computer it paints everything itself and saves a full-colour picture. Two folders, each
optional, add the real thing (the window asks for them; they are remembered in ~/.fallout_map_maker.json):

  Fallout 2          the game's own 256 colours (so the picture is exactly what the game can show, and the game's
                     worldmap tiles can be written: WRLDMP00.FRM onward, 350x300 each), its place circles and its
                     lettering
  Fallout: Sonora    Sonora's own art set into the map (its ruined towns, its crater, its surface grain, its sea
                     with pale green shallows) and the land's colours taken to Sonora's, so the map looks like
                     Sonora's. That art is Sonora's authors': it is read from your own copy and never shipped here,
                     and a map made with it carries their work.

Inside the FOC project both are found by themselves (base/ and the Sonora install in tools/sources.json).
"""

from __future__ import annotations

import argparse
import json
import sys
import threading
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw
from scipy import ndimage as ndi

sys.path.insert(0, str(Path(__file__).resolve().parent))
import gamefiles as G                 # noqa: E402
import mapstyle as S                  # noqa: E402

VERSION = "1.1"
# what comes built into the program that is given away (tools/map_maker_repo.py puts it beside this file, and
# PyInstaller inside the .exe): Sonora's world map, with its authors' leave and to their credit, and Fallout 2's
# 256 colours. Inside the FOC project there is no such folder and the project's own games are used.
BUILT_IN = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent)) / "mapmaker_data"
SONORA_CREDIT = ('Fallout: Sonora (2020-2021) by Alexander "BLACK DESIGNER" Poshelyuzhin and Alexander "Red888guns" '
                 "Berezin and their team")
TILE_W, TILE_H = S.TILE_W, S.TILE_H
CONFIG = Path.home() / ".fallout_map_maker.json"
HILLS_FROM = ("Rougher and darker", "Rougher", "Darker", "Lighter")
TOWN_SIZES = {"A few buildings": 5, "Small town": 11, "Town": 20, "Large town": 30, "City": 60}
CIRCLE_SIZES = ("Small", "Medium", "Large")
CIRCLE_RADIUS = {"Small": 6, "Medium": 12, "Large": 24}
GREEN = np.array([0.0, 255.0, 0.0])
KINDS = ("town", "crater", "burn", "pit", "circle")
DEFAULTS = dict(across=4, down=3, hills_from=HILLS_FROM[0], hills_cover=0.40, hills_soft=0.15, follow=0.6,
                water=True, water_sens=0.5, pale_lift=0.0, tones=0.85, seed=11, grid=True, sonora=True,
                draws=False)


# ---------------------------------------------------------------- the user's own game files

def found_folders() -> dict:
    """The folders remembered from last time; inside the FOC project, its own."""
    out = {}
    root = Path(__file__).resolve().parent.parent
    if (root / "base" / "master.dat").is_file():
        out["fallout2"] = str(root / "base")
    try:
        out["sonora"] = json.loads((root / "tools" / "sources.json").read_text(encoding="utf-8"))["sonora"]["path"]
    except (OSError, KeyError, ValueError, TypeError):
        pass
    try:
        out.update({k: v for k, v in json.loads(CONFIG.read_text(encoding="utf-8")).items() if v})
    except (OSError, ValueError):
        pass
    return out


class Game:
    """What the user's own installs give: Fallout 2's colours, circles and lettering; Sonora's world map."""

    def __init__(self, fallout2: str | None = None, sonora: str | None = None, built_in: bool = True):
        self.fallout2 = self.sonora = ""
        self.pal = self.circles = self.font = None
        self._sonora_folder = None
        self._sonora_src = None
        self._sonora_picture = None
        self.built_in_colours = self.built_in_sonora = False
        if built_in:
            try:
                self.pal = np.array(json.loads((BUILT_IN / "fallout2_palette.json").read_text(encoding="utf-8")), np.uint8)
                assert self.pal.shape == (256, 3)
                self.built_in_colours = True
            except (OSError, ValueError, AssertionError):
                self.pal = None
            if (BUILT_IN / "sonora_worldmap.png").is_file():
                self._sonora_picture = BUILT_IN / "sonora_worldmap.png"
                self.sonora, self.built_in_sonora = "built in", True
        if fallout2:
            self.set_fallout2(fallout2)
        if sonora:
            self.set_sonora(sonora)

    def set_fallout2(self, path: str) -> str:
        """Take a Fallout 2 folder; says what went wrong, or nothing."""
        try:
            g = G.GameFolder(path)
            pal = S.palette_rgb(g.read("color.pal"))
        except (OSError, KeyError, ValueError) as e:
            return f"No Fallout 2 in that folder ({e})."
        self.pal, self.circles, self.font = pal, None, None
        self.fallout2 = str(path)
        try:                                  # the circles and the lettering: nice to have
            lst = [ln.split(";")[0].split(",")[0].strip() for ln in g.read("art\\intrface\\intrface.lst").decode("cp1252").splitlines()]
            lst = [n for n in lst if n]
            self.circles = {n: G.frm_first_frame(g.read("art\\intrface\\" + lst[336 + i])) for i, n in enumerate(CIRCLE_SIZES)}
            self.font = G.Font(g.read("font1.aaf"))
        except (OSError, KeyError, ValueError, IndexError):
            self.circles = self.font = None
        return ""

    def set_sonora(self, path: str) -> str:
        try:
            g = G.GameFolder(path)
            if not (g.has("art\\intrface\\wrldmp23.frm") and g.has("color.pal")):
                return "That folder has no Fallout: Sonora world map in it."
        except OSError as e:
            return f"That folder could not be read ({e})."
        self.sonora, self._sonora_folder, self._sonora_src, self.built_in_sonora = str(path), g, None, False
        return ""

    @property
    def sonora_src(self):
        """Sonora's world map, read the first time it is wanted."""
        if self._sonora_src is None and self._sonora_folder is not None:
            self._sonora_src = S.sonora_rgb(self._sonora_folder.read)
        elif self._sonora_src is None and self._sonora_picture is not None:
            self._sonora_src = S.sonora_from_picture(np.asarray(Image.open(self._sonora_picture).convert("RGB")))
        return self._sonora_src

    def remember(self) -> None:
        try:
            CONFIG.write_text(json.dumps(dict(fallout2=self.fallout2, sonora="" if self.built_in_sonora else self.sonora),
                                         indent=1), encoding="utf-8")
        except OSError:
            pass


# ---------------------------------------------------------------- the ground, read from a picture

def fit(src: Image.Image, w: int, h: int) -> Image.Image:
    """The picture at w x h, its middle kept: cut to the shape first, never squashed."""
    sw, sh = src.size
    if sw * h > sh * w:
        nw = max(int(round(sh * w / h)), 1)
        box = ((sw - nw) // 2, 0, (sw - nw) // 2 + nw, sh)
    else:
        nh = max(int(round(sw * h / w)), 1)
        box = (0, (sh - nh) // 2, sw, (sh - nh) // 2 + nh)
    return src.convert("RGB").crop(box).resize((w, h), Image.LANCZOS)


def terrain_from_picture(src: Image.Image, s: dict) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """(heights in metres, hills 0..1, water) for a picture, by the settings."""
    w, h = s["across"] * TILE_W, s["down"] * TILE_H
    a = np.asarray(fit(src, w, h)).astype(float)
    r, g, b = a[..., 0], a[..., 1], a[..., 2]
    lum = a.mean(2)
    water = np.zeros((h, w), bool)
    if s["water"]:
        blue = ndi.gaussian_filter((b - np.maximum(r, g * 0.92)) / (lum + 30.0), 1.5)
        water = ndi.binary_opening(blue > 0.22 - 0.18 * s["water_sens"], np.ones((3, 3)))
        lab, n = ndi.label(water)
        if n:
            sizes = ndi.sum(water, lab, range(1, n + 1))
            water = np.isin(lab, 1 + np.nonzero(sizes >= 80)[0])
            water = ndi.gaussian_filter(water.astype(float), 2.0) > 0.5       # a shore, not a row of pixels
    land = ~water
    if not land.any():
        land = np.ones((h, w), bool)

    def norm(v):
        lo, hi = np.percentile(v[land], [5, 95])
        return np.clip((v - lo) / (hi - lo + 1e-6), 0, 1)

    soft = ndi.gaussian_filter(lum, 1.5)
    dark = 1 - norm(ndi.gaussian_filter(lum, 3))
    rough = norm(ndi.gaussian_filter(np.sqrt(np.maximum(ndi.uniform_filter(soft ** 2, 9)
                                                        - ndi.uniform_filter(soft, 9) ** 2, 0)), 4))
    measure = {"Rougher and darker": 0.6 * rough + 0.4 * dark, "Rougher": rough, "Darker": dark,
               "Lighter": 1 - dark}[s["hills_from"]]
    # where the picture gives no reason to choose (a flat colour), soft noise does, so the share asked for is
    # made up of whole hills and not a half-hill haze over everything
    tie = ndi.gaussian_filter(np.random.default_rng(int(s["seed"])).standard_normal((h, w)), 18)
    measure = measure + 0.03 * tie / (np.abs(tie).max() + 1e-9)
    cover = float(np.clip(s["hills_cover"], 0.0, 1.0))
    if cover <= 0:
        m = np.zeros((h, w))
    else:
        thr = np.quantile(measure[land], 1 - cover)           # that share of the land is hills
        m = S.smoothstep(thr - s["hills_soft"], thr + s["hills_soft"] + 1e-6, measure)
    m[water] = 0
    m = ndi.gaussian_filter(m, 2.0)
    detail = soft - ndi.gaussian_filter(lum, 14)              # the picture's own ridges and hollows
    z = 110.0 * ndi.gaussian_filter(m, 10) + s["follow"] * 2.2 * detail * (0.25 + 0.75 * m)
    z[water] = 0
    return z, m, water


# ---------------------------------------------------------------- the map painted

def render(src: Image.Image, s: dict, places: list[dict], game: Game) -> tuple[np.ndarray, np.ndarray | None]:
    """The map: (RGB, the same as indices into Fallout 2's colours or None without them),
    (down * 300) x (across * 350)."""
    z, m, water = terrain_from_picture(src, s)
    h, w = z.shape
    towns, burns, pits = [], [], []
    for i, p in enumerate(places):
        x, y = int(round(p["x"] * w)), int(round(p["y"] * h))
        if p["kind"] == "town":
            towns.append((x, y, int(p.get("size", 20))))
        elif p["kind"] == "crater":
            burns.append((x, y, 42, 46, True, bool(i % 2)))
        elif p["kind"] == "burn":
            burns.append((x, y, 20, 12, False, False))
        elif p["kind"] == "pit":
            pits.append((x, y))
    acc = S.flow_accumulation(ndi.gaussian_filter(z, 2.0)) if s["draws"] else None
    common = dict(seed=int(s["seed"]), hills=m, water=water, towns=towns, burns=burns, pits=pits, grid=bool(s["grid"]))
    sonora_src = game.sonora_src if s["sonora"] else None
    if sonora_src is not None:                                # Sonora's sea and colours with its art
        img = S.paint_map(z, acc, sonora_src=sonora_src, sea=True, tones=float(s["tones"]), pale_lift=0.0,
                          late_lift=float(s["pale_lift"]), **common)
    else:
        img = S.paint_map(z, acc, sonora_src=None, pale_lift=float(s["pale_lift"]), **common)
    if game.pal is None:
        return np.clip(img, 0, 255).astype(np.uint8), None
    idx = S.quantise(img, game.pal)
    return game.pal[idx], idx


def with_circles(rgb: np.ndarray, places: list[dict], game: Game) -> np.ndarray:
    """The picture with the places' circles and names: the game's own circle art and lettering when Fallout 2 is
    there, drawn ones when it is not."""
    marks = [p for p in places if p["kind"] == "circle"]
    if not marks:
        return rgb
    H, W = rgb.shape[:2]
    if game.circles is not None and game.font is not None:
        img = rgb.astype(float)
        pal = game.pal.astype(float)
        for p in marks:
            cw, ch, px = game.circles[p.get("size", "Large")]
            x, y = int(round(p["x"] * W)) - cw // 2, int(round(p["y"] * H)) - ch // 2
            for gy in range(ch):
                for gx in range(cw):
                    v = px[gy, gx]
                    if v and 0 <= y + gy < H and 0 <= x + gx < W:
                        f = min(1.0, pal[v].mean() / 255.0)
                        img[y + gy, x + gx] = img[y + gy, x + gx] * (1 - f) + GREEN * f
            name = p.get("name", "")
            if name:
                tw = game.font.width(name)
                game.font.draw(img, name, x + cw // 2 - tw // 2 + 1, y + ch + 3 + 1, (0, 0, 0))
                game.font.draw(img, name, x + cw // 2 - tw // 2, y + ch + 3, GREEN)
        return np.clip(img, 0, 255).astype(np.uint8)
    im = Image.fromarray(rgb).convert("RGBA")
    over = Image.new("RGBA", im.size, (0, 0, 0, 0))
    dr = ImageDraw.Draw(over)
    for p in marks:
        r = CIRCLE_RADIUS[p.get("size", "Large")]
        x, y = p["x"] * W, p["y"] * H
        dr.ellipse([x - r, y - r, x + r, y + r], fill=(0, 255, 0, 70), outline=(40, 255, 40, 230), width=2)
        name = p.get("name", "")
        if name:
            tw = dr.textlength(name)
            dr.text((x - tw / 2 + 1, y + r + 4), name, fill=(0, 0, 0, 255))
            dr.text((x - tw / 2, y + r + 3), name, fill=(40, 255, 40, 255))
    return np.asarray(Image.alpha_composite(im, over).convert("RGB"))


def write_tiles(idx: np.ndarray, folder: Path) -> int:
    """The game's worldmap tiles for the map, WRLDMP00.FRM onward, row by row."""
    across, down = idx.shape[1] // TILE_W, idx.shape[0] // TILE_H
    folder.mkdir(parents=True, exist_ok=True)
    for t in range(across * down):
        ty, tx = (t // across) * TILE_H, (t % across) * TILE_W
        (folder / f"WRLDMP{t:02d}.FRM").write_bytes(S.tile_bytes(idx[ty:ty + TILE_H, tx:tx + TILE_W]))
    return across * down


def tiles_for(src: Image.Image, across: int = 4) -> tuple[int, int]:
    """A whole number of tiles down that keeps the picture's shape, for that many across."""
    w, h = src.size
    return across, int(np.clip(round(across * TILE_W * h / (w * TILE_H)), 1, 8))


# ---------------------------------------------------------------- the window

class App:
    def __init__(self, root, hidden: bool = False, game: Game | None = None):
        import tkinter as tk
        from tkinter import ttk
        self.tk, self.ttk, self.root = tk, ttk, root
        root.title(f"Fallout Map Maker {VERSION}")
        if game is None:
            f = found_folders()
            game = Game(f.get("fallout2"), f.get("sonora"))
        self.game = game
        self.src: Image.Image | None = None
        self.src_path = ""
        self.rgb: np.ndarray | None = None        # the painted map
        self.idx: np.ndarray | None = None        # and in Fallout 2's colours, when they are there
        self.places: list[dict] = []
        self.stale = False                        # the places or settings changed since the map was painted
        self.busy = False
        self._done = None
        self._photo = None
        bold = ("Segoe UI", 9, "bold")

        left = ttk.Frame(root, padding=8)
        left.pack(side="left", fill="y")
        right = ttk.Frame(root)
        right.pack(side="right", fill="both", expand=True)
        tabs = ttk.Notebook(left)
        tabs.pack(fill="x")
        ground, spots, files = (ttk.Frame(tabs, padding=8) for _ in range(3))
        tabs.add(ground, text="1. Ground")
        tabs.add(spots, text="2. Places")
        tabs.add(files, text="3. Save")

        def button(parent, text, cmd):
            b = ttk.Button(parent, text=text, command=cmd)
            b.pack(fill="x", pady=1)
            return b

        def slider(parent, text, lo, hi, value):
            ttk.Label(parent, text=text).pack(anchor="w")
            v = tk.DoubleVar(value=value)
            ttk.Scale(parent, from_=lo, to=hi, variable=v, command=lambda e: self.changed()).pack(fill="x")
            return v

        # ---- 1. the picture and the ground
        button(ground, "Open a picture of a map...", self.open_picture)
        row = ttk.Frame(ground)
        row.pack(fill="x", pady=2)
        ttk.Label(row, text="Tiles across").pack(side="left")
        self.v_across = tk.IntVar(value=DEFAULTS["across"])
        ttk.Spinbox(row, from_=1, to=8, width=3, textvariable=self.v_across, command=self.changed).pack(side="left", padx=3)
        ttk.Label(row, text="down").pack(side="left")
        self.v_down = tk.IntVar(value=DEFAULTS["down"])
        ttk.Spinbox(row, from_=1, to=8, width=3, textvariable=self.v_down, command=self.changed).pack(side="left", padx=3)
        self.size_label = ttk.Label(ground, text="")
        self.size_label.pack(anchor="w")
        ttk.Separator(ground).pack(fill="x", pady=5)
        ttk.Label(ground, text="Hills are where the picture is").pack(anchor="w")
        self.v_from = tk.StringVar(value=DEFAULTS["hills_from"])
        cb = ttk.Combobox(ground, values=HILLS_FROM, textvariable=self.v_from, state="readonly")
        cb.pack(fill="x")
        cb.bind("<<ComboboxSelected>>", lambda e: self.changed())
        self.v_cover = slider(ground, "How much of the land is hills", 0.0, 0.9, DEFAULTS["hills_cover"])
        self.v_soft = slider(ground, "How soft the hills' edge is", 0.02, 0.4, DEFAULTS["hills_soft"])
        self.v_follow = slider(ground, "How closely hills follow the picture", 0.0, 1.5, DEFAULTS["follow"])
        self.v_water = tk.BooleanVar(value=DEFAULTS["water"])
        ttk.Checkbutton(ground, text="Blue is water", variable=self.v_water, command=self.changed).pack(anchor="w")
        self.v_wsens = slider(ground, "How readily blue counts as water", 0.0, 1.0, DEFAULTS["water_sens"])
        self.v_lift = slider(ground, "Brighten the pale ground", 0.0, 0.35, DEFAULTS["pale_lift"])
        row = ttk.Frame(ground)
        row.pack(fill="x", pady=2)
        ttk.Label(row, text="Variation").pack(side="left")
        self.v_seed = tk.IntVar(value=DEFAULTS["seed"])
        ttk.Spinbox(row, from_=1, to=9999, width=6, textvariable=self.v_seed, command=self.changed).pack(side="left", padx=3)
        self.v_grid = tk.BooleanVar(value=DEFAULTS["grid"])
        ttk.Checkbutton(ground, text="Grid lines", variable=self.v_grid, command=self.changed).pack(anchor="w")
        self.v_draws = tk.BooleanVar(value=DEFAULTS["draws"])
        ttk.Checkbutton(ground, text="Draws and rivers (adds about a minute)", variable=self.v_draws,
                        command=self.changed).pack(anchor="w")
        ttk.Separator(ground).pack(fill="x", pady=5)
        self.v_sonora = tk.BooleanVar(value=DEFAULTS["sonora"] and bool(self.game.sonora))
        self.sonora_check = ttk.Checkbutton(ground, text="Sonora's art (off: everything is drawn)",
                                            variable=self.v_sonora, command=self.changed)
        self.sonora_check.pack(anchor="w")
        self.v_tones = slider(ground, "How close to Sonora's own colours", 0.0, 1.0, DEFAULTS["tones"])

        # ---- 2. places
        ttk.Label(spots, text="Pick one, then click the map", font=bold).pack(anchor="w")
        self.v_tool = tk.StringVar(value="none")
        for text, val in (("Nothing (just look)", "none"), ("Town", "town"), ("Crater (a bomb's)", "crater"),
                          ("Burn (a lesser one)", "burn"), ("Meteor pit", "pit"),
                          ("The game's circle and name", "circle"), ("Remove the nearest", "remove")):
            ttk.Radiobutton(spots, text=text, variable=self.v_tool, value=val).pack(anchor="w")
        ttk.Separator(spots).pack(fill="x", pady=5)
        row = ttk.Frame(spots)
        row.pack(fill="x", pady=2)
        ttk.Label(row, text="A town is a").pack(side="left")
        self.v_town = tk.StringVar(value="Town")
        ttk.Combobox(row, values=list(TOWN_SIZES), textvariable=self.v_town, state="readonly", width=14).pack(side="left", padx=3)
        row = ttk.Frame(spots)
        row.pack(fill="x", pady=2)
        ttk.Label(row, text="A circle is").pack(side="left")
        self.v_circle = tk.StringVar(value="Large")
        ttk.Combobox(row, values=CIRCLE_SIZES, textvariable=self.v_circle, state="readonly", width=8).pack(side="left", padx=3)
        row = ttk.Frame(spots)
        row.pack(fill="x", pady=2)
        ttk.Label(row, text="and is named").pack(side="left")
        self.v_name = tk.StringVar(value="")
        ttk.Entry(row, textvariable=self.v_name, width=18).pack(side="left", padx=3)
        ttk.Label(spots, text="Towns, craters, burns and pits show after\nyou paint the map again.", justify="left").pack(anchor="w", pady=6)

        # ---- 3. saving, and the user's own game files
        button(files, "Save the picture...", lambda: self.save_picture(False))
        button(files, "Save the picture with circles...", lambda: self.save_picture(True))
        button(files, "Save the game's tiles...", self.save_tiles)
        ttk.Separator(files).pack(fill="x", pady=5)
        button(files, "Open a project...", self.open_project)
        button(files, "Save the project...", self.save_project)
        ttk.Separator(files).pack(fill="x", pady=5)
        ttk.Label(files, text="Your own games (optional)", font=bold).pack(anchor="w")
        ttk.Label(files, text="Nothing here is needed. Fallout 2 adds the game's own place circles and lettering.",
                  wraplength=250, justify="left").pack(anchor="w")
        button(files, "Fallout 2 folder...", self.pick_fallout2)
        self.f2_label = ttk.Label(files, text="", wraplength=250, justify="left")
        self.f2_label.pack(anchor="w")
        button(files, "Fallout: Sonora folder...", self.pick_sonora)
        self.sonora_label = ttk.Label(files, text="", wraplength=250, justify="left")
        self.sonora_label.pack(anchor="w")

        # ---- always there
        ttk.Separator(left).pack(fill="x", pady=6)
        self.paint_button = button(left, "Paint the map", self.paint)
        self.v_show = tk.StringVar(value="map")
        row = ttk.Frame(left)
        row.pack(fill="x", pady=3)
        ttk.Radiobutton(row, text="Show the map", variable=self.v_show, value="map", command=self.redraw).pack(side="left")
        ttk.Radiobutton(row, text="the picture", variable=self.v_show, value="picture", command=self.redraw).pack(side="left")
        self.v_actual = tk.BooleanVar(value=False)
        ttk.Checkbutton(left, text="Actual size (as the game shows it)", variable=self.v_actual, command=self.redraw).pack(anchor="w")
        self.status = ttk.Label(left, text="Open a picture of a map to begin.", wraplength=270, justify="left")
        self.status.pack(anchor="w", pady=6)

        self.canvas = tk.Canvas(right, bg="#1e1c19", highlightthickness=0, width=900, height=620)
        xs = ttk.Scrollbar(right, orient="horizontal", command=self.canvas.xview)
        ys = ttk.Scrollbar(right, orient="vertical", command=self.canvas.yview)
        self.canvas.configure(xscrollcommand=xs.set, yscrollcommand=ys.set)
        ys.pack(side="right", fill="y")
        xs.pack(side="bottom", fill="x")
        self.canvas.pack(fill="both", expand=True)
        self.canvas.bind("<Button-1>", self.click)
        self.canvas.bind("<Configure>", lambda e: self.redraw())
        self.scale = 1.0
        self.show_games()
        if hidden:
            root.withdraw()

    # ------------------------------------------------------------ the user's games
    def show_games(self) -> None:
        g = self.game
        if g.pal is None:
            self.f2_label.configure(text="Not set: pictures are saved in full colour, circles are drawn, and the "
                                         "game's tiles cannot be written.")
        elif g.circles is None:
            self.f2_label.configure(text="Not set. The game's colours are built in, so its tiles can be written; "
                                         "circles and names are drawn.")
        else:
            self.f2_label.configure(text="Found: the game's own circles and lettering.")
        if g.built_in_sonora:
            self.sonora_label.configure(text="Built in: art from " + SONORA_CREDIT + ", used with their leave. "
                                             "Credit them when you share a map made with it.")
            self.sonora_check.state(["!disabled"])
        elif g.sonora:
            self.sonora_label.configure(text="Found: its art can be set into the map (tab 1).")
            self.sonora_check.state(["!disabled"])
        else:
            self.sonora_label.configure(text="Not set: towns, burns and water are drawn.")
            self.v_sonora.set(False)
            self.sonora_check.state(["disabled"])

    def pick_fallout2(self) -> None:
        from tkinter import filedialog, messagebox
        path = filedialog.askdirectory(title="The folder Fallout 2 is installed in (it holds master.dat)")
        if path:
            wrong = self.game.set_fallout2(path)
            if wrong:
                messagebox.showinfo("Fallout Map Maker", wrong)
            self.game.remember()
            self.show_games()
            self.changed()

    def pick_sonora(self) -> None:
        from tkinter import filedialog, messagebox
        path = filedialog.askdirectory(title="The folder Fallout: Sonora is installed in")
        if path:
            wrong = self.game.set_sonora(path)
            if wrong:
                messagebox.showinfo("Fallout Map Maker", wrong)
            else:
                self.v_sonora.set(True)
            self.game.remember()
            self.show_games()
            self.changed()

    # ------------------------------------------------------------ state
    def settings(self) -> dict:
        return dict(across=int(self.v_across.get()), down=int(self.v_down.get()), hills_from=self.v_from.get(),
                    hills_cover=float(self.v_cover.get()), hills_soft=float(self.v_soft.get()),
                    follow=float(self.v_follow.get()), water=bool(self.v_water.get()),
                    water_sens=float(self.v_wsens.get()), pale_lift=float(self.v_lift.get()),
                    tones=float(self.v_tones.get()), seed=int(self.v_seed.get()), grid=bool(self.v_grid.get()),
                    sonora=bool(self.v_sonora.get()), draws=bool(self.v_draws.get()))

    def apply_settings(self, s: dict) -> None:
        s = {**DEFAULTS, **s}
        for var, key in ((self.v_across, "across"), (self.v_down, "down"), (self.v_from, "hills_from"),
                         (self.v_cover, "hills_cover"), (self.v_soft, "hills_soft"), (self.v_follow, "follow"),
                         (self.v_water, "water"), (self.v_wsens, "water_sens"), (self.v_lift, "pale_lift"),
                         (self.v_tones, "tones"), (self.v_seed, "seed"), (self.v_grid, "grid"), (self.v_draws, "draws")):
            var.set(s[key])
        self.v_sonora.set(bool(s["sonora"]) and bool(self.game.sonora))

    def size(self) -> tuple[int, int]:
        return int(self.v_across.get()) * TILE_W, int(self.v_down.get()) * TILE_H

    def say(self, text: str) -> None:
        self.status.configure(text=text)

    def changed(self) -> None:
        w, h = self.size()
        self.size_label.configure(text=f"The map will be {w} x {h} pixels ({w // TILE_W * (h // TILE_H)} tiles).")
        if self.rgb is not None:
            self.stale = True
            self.say("Changed since the map was painted. Paint the map to see it.")
        if self.v_show.get() == "picture" or self.rgb is None:
            self.redraw()

    # ------------------------------------------------------------ the picture and the view
    def load_picture(self, path: str) -> None:
        self.src = Image.open(path).convert("RGB")
        self.src_path = str(path)
        self.rgb = self.idx = None
        self.stale = False

    def open_picture(self) -> None:
        from tkinter import filedialog, messagebox
        path = filedialog.askopenfilename(title="A picture of a map",
                                          filetypes=[("Pictures", "*.png *.jpg *.jpeg *.webp *.bmp *.gif *.tif *.tiff"), ("All files", "*.*")])
        if not path:
            return
        try:
            self.load_picture(path)
        except Exception as e:
            messagebox.showerror("Fallout Map Maker", f"That picture could not be opened:\n{e}")
            return
        self.v_down.set(tiles_for(self.src, int(self.v_across.get()))[1])
        self.places = []
        self.v_show.set("map")
        self.changed()
        self.redraw()
        self.say("Set the ground and the places, then Paint the map.")

    def shown(self) -> Image.Image | None:
        """What the canvas shows, at the map's own size."""
        w, h = self.size()
        if self.v_show.get() == "map" and self.rgb is not None:
            return Image.fromarray(with_circles(self.rgb, self.places, self.game))
        if self.src is not None:
            return fit(self.src, w, h)
        return None

    def redraw(self) -> None:
        from PIL import ImageTk
        self.canvas.delete("all")
        im = self.shown()
        if im is None:
            return
        cw, ch = max(self.canvas.winfo_width(), 50), max(self.canvas.winfo_height(), 50)
        self.scale = 1.0 if self.v_actual.get() else min(cw / im.width, ch / im.height, 1.0)
        if self.scale != 1.0:
            im = im.resize((max(int(im.width * self.scale), 1), max(int(im.height * self.scale), 1)), Image.BILINEAR)
        self._photo = ImageTk.PhotoImage(im)
        self.canvas.create_image(0, 0, anchor="nw", image=self._photo)
        self.canvas.configure(scrollregion=(0, 0, im.width, im.height))
        on_map = self.v_show.get() == "map" and self.rgb is not None
        colours = {"town": "#e8e0d0", "crater": "#ff6a30", "burn": "#ffa040", "pit": "#c0a0ff", "circle": "#40ff40"}
        for p in self.places:                                 # marks for what the painted map does not show yet
            if on_map and (p["kind"] == "circle" or not self.stale):
                continue
            x, y = p["x"] * im.width, p["y"] * im.height
            r = 6 if p["kind"] != "circle" else CIRCLE_RADIUS[p.get("size", "Large")] * self.scale
            self.canvas.create_oval(x - r, y - r, x + r, y + r, outline=colours[p["kind"]], width=2)
            label = p.get("name") or (p["kind"] if p["kind"] != "town" else next(k for k, v in TOWN_SIZES.items() if v == p["size"]))
            self.canvas.create_text(x, y + r + 8, text=label, fill=colours[p["kind"]], font=("Segoe UI", 8))

    def click(self, event) -> None:
        tool = self.v_tool.get()
        im_w, im_h = [v * self.scale for v in self.size()]
        if tool == "none" or (self.src is None and self.rgb is None):
            return
        x, y = self.canvas.canvasx(event.x) / im_w, self.canvas.canvasy(event.y) / im_h
        if 0 <= x <= 1 and 0 <= y <= 1:
            self.place(tool, x, y)

    def place(self, tool: str, x: float, y: float) -> None:
        """Set a place at a point (fractions of the map), or take the nearest away."""
        if tool == "remove":
            if self.places:
                w, h = self.size()
                i = min(range(len(self.places)), key=lambda k: ((self.places[k]["x"] - x) * w) ** 2 + ((self.places[k]["y"] - y) * h) ** 2)
                self.places.pop(i)
        elif tool == "town":
            self.places.append(dict(kind="town", x=x, y=y, size=TOWN_SIZES[self.v_town.get()]))
        elif tool == "circle":
            self.places.append(dict(kind="circle", x=x, y=y, size=self.v_circle.get(), name=self.v_name.get().strip()))
        elif tool in KINDS:
            self.places.append(dict(kind=tool, x=x, y=y))
        else:
            return
        if tool != "circle" and self.rgb is not None:
            self.stale = True
            self.say("Places changed. Paint the map to see them painted.")
        self.redraw()

    # ------------------------------------------------------------ painting
    def paint(self, wait: bool = False) -> None:
        from tkinter import messagebox
        if self.busy:
            return
        if self.src is None:
            messagebox.showinfo("Fallout Map Maker", "Open a picture of a map first.")
            return
        s, places, src = self.settings(), [dict(p) for p in self.places], self.src
        self.busy = True
        self.paint_button.state(["disabled"])
        self.say("Painting... about 20 seconds for a large map" + (", a minute more for the draws." if s["draws"] else "."))

        def work():
            try:
                self._done = ("ok", render(src, s, places, self.game))
            except Exception as e:                            # shown to the user, not lost in a thread
                self._done = ("error", f"{type(e).__name__}: {e}")

        if wait:
            work()
            self.finish()
            return
        threading.Thread(target=work, daemon=True).start()
        self.root.after(200, self.poll)

    def poll(self) -> None:
        if self._done is None:
            self.root.after(200, self.poll)
        else:
            self.finish()

    def finish(self) -> None:
        kind, value = self._done
        self._done = None
        self.busy = False
        self.paint_button.state(["!disabled"])
        if kind == "ok":
            (self.rgb, self.idx), self.stale = value, False
            self.v_show.set("map")
            self.say("Painted. Save the picture or the game's tiles (tab 3), or change something and paint again.")
            self.redraw()
        else:
            self.say("Painting failed: " + value)

    # ------------------------------------------------------------ saving
    def need_map(self) -> bool:
        from tkinter import messagebox
        if self.rgb is None:
            messagebox.showinfo("Fallout Map Maker", "Paint the map first.")
            return False
        if self.stale and not messagebox.askyesno("Fallout Map Maker", "The settings or places changed since the map was "
                                                  "painted, and the painted map does not show them.\n\nSave the map as it was painted?"):
            return False
        return True

    def save_picture(self, circles: bool) -> None:
        from tkinter import filedialog
        if not self.need_map():
            return
        path = filedialog.asksaveasfilename(title="Save the picture", defaultextension=".png", filetypes=[("PNG picture", "*.png")])
        if path:
            Image.fromarray(with_circles(self.rgb, self.places, self.game) if circles else self.rgb).save(path)
            self.say(f"Saved {path}")

    def save_tiles(self) -> None:
        from tkinter import filedialog, messagebox
        if not self.need_map():
            return
        if self.idx is None:
            messagebox.showinfo("Fallout Map Maker", "The game's tiles are written in Fallout 2's own 256 colours.\n\n"
                                "Set your Fallout 2 folder (below), paint the map again, then save the tiles.")
            return
        folder = filedialog.askdirectory(title="A folder for the game's tiles (WRLDMP00.FRM onward)")
        if folder:
            n = write_tiles(self.idx, Path(folder))
            self.say(f"Wrote {n} tiles to {folder}. The game also needs worldmap.txt set to "
                     f"{self.idx.shape[1] // TILE_W} tiles across.")

    def project(self) -> dict:
        return dict(picture=self.src_path, settings=self.settings(), places=[dict(p) for p in self.places])

    def load_project(self, data: dict) -> None:
        self.load_picture(data["picture"])
        self.apply_settings(data.get("settings", {}))
        self.places = [dict(p) for p in data.get("places", []) if p.get("kind") in KINDS]
        self.changed()
        self.redraw()

    def save_project(self) -> None:
        from tkinter import filedialog
        path = filedialog.asksaveasfilename(title="Save the project", defaultextension=".json", filetypes=[("Map project", "*.json")])
        if path:
            Path(path).write_text(json.dumps(self.project(), indent=1), encoding="utf-8")
            self.say(f"Saved {path}")

    def open_project(self) -> None:
        from tkinter import filedialog, messagebox
        path = filedialog.askopenfilename(title="Open a project", filetypes=[("Map project", "*.json")])
        if not path:
            return
        try:
            self.load_project(json.loads(Path(path).read_text(encoding="utf-8")))
            self.say("Project opened. Paint the map to see it.")
        except Exception as e:
            messagebox.showerror("Fallout Map Maker", f"That project could not be opened:\n{e}")


def main() -> int:
    ap = argparse.ArgumentParser(description="Turn a picture of a map into a Fallout-style world map.")
    ap.add_argument("--picture", help="paint this picture with no window")
    ap.add_argument("--project", help="a project file (its picture, settings and places), with no window")
    ap.add_argument("--out", help="where the painted picture goes (with --picture or --project)")
    ap.add_argument("--tiles", help="a folder for the game's tiles (needs Fallout 2's colours)")
    ap.add_argument("--circles", action="store_true", help="draw the project's circles on the picture")
    ap.add_argument("--fallout2", help="your Fallout 2 folder, for the game's colours, circles and tiles")
    ap.add_argument("--sonora", help="your Fallout: Sonora folder, for its art")
    ap.add_argument("--no-games", action="store_true", help="use no game folders, whatever is remembered")
    ap.add_argument("--drawn", action="store_true", help="use nothing built in either: everything drawn, full colour")
    args = ap.parse_args()
    if args.picture or args.project:
        f = {} if args.no_games else found_folders()
        game = Game(args.fallout2 or f.get("fallout2"), args.sonora or f.get("sonora"), built_in=not args.drawn)
        s, places = dict(DEFAULTS), []
        picture = args.picture
        if args.project:
            data = json.loads(Path(args.project).read_text(encoding="utf-8"))
            s.update(data.get("settings", {}))
            places = data.get("places", [])
            picture = picture or data["picture"]
        src = Image.open(picture).convert("RGB")
        if not args.project:
            s["across"], s["down"] = tiles_for(src, s["across"])
        rgb, idx = render(src, s, places, game)
        if args.out:
            Image.fromarray(with_circles(rgb, places, game) if args.circles else rgb).save(args.out)
            print(f"wrote {args.out} ({rgb.shape[1]} x {rgb.shape[0]})")
        if args.tiles:
            if idx is None:
                sys.exit("the game's tiles need Fallout 2's colours: give --fallout2 DIR")
            print(f"wrote {write_tiles(idx, Path(args.tiles))} tiles to {args.tiles}")
        return 0
    import tkinter as tk
    root = tk.Tk()
    App(root)
    root.mainloop()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
