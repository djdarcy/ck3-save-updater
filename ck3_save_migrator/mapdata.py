"""The target game's map facts a migration needs: which provinces are impassable.

1.20's map rework made some 1.8.1 land provinces impassable (Tibet, the Ordos: province 9542 among them). A map
unit standing on one has no barony to be filed under, and the game crashes when it files the unit (2026-10-27,
the 989.1.1 crash at ck3+0xb064e8). ``map_data/default.map`` lists them as ``impassable_mountains`` and
``impassable_seas``, each a ``LIST { ... }`` or a ``RANGE { first last }``.
"""
from __future__ import annotations

import re
from functools import lru_cache
from pathlib import Path

_CLASS = re.compile(r"(?m)^\s*(impassable_mountains|impassable_seas)\s*=\s*(LIST|RANGE)\s*\{([^}]*)\}")


def parse_impassable(text: str) -> frozenset[int]:
    out: set[int] = set()
    for _kind, form, body in _CLASS.findall(re.sub(r"#[^\n]*", "", text)):
        nums = [int(x) for x in body.split()]
        if form == "LIST":
            out.update(nums)
        elif len(nums) == 2:
            out.update(range(nums[0], nums[1] + 1))
    return frozenset(out)


_BARONY = re.compile(r"(?<![\w.])(b_[\w\-']+)\s*=\s*\{[^{}]*?\bprovince\s*=\s*(\d+)")


@lru_cache(maxsize=4)
def barony_provinces(game_dir: Path) -> dict[str, int]:
    """Barony key -> its province, from the game's ``common/landed_titles``: a barony is ``b_x = { province = N }``."""
    # read through the tokenizing title tree: the old regex assumed no nested block comes before `province =`, and
    # missed 14 baronies of 1.21's files (b_leeds, b_pockington, b_riau, b_timika...; the F7 audit, 2026-11-18)
    from .deadtitles import title_tree
    d = Path(game_dir) / "common" / "landed_titles"
    return dict(title_tree(d)[1]) if d.exists() else {}


_WATER = re.compile(r"(?m)^\s*(sea_zones|river_provinces|lakes|impassable_seas)\s*=\s*(LIST|RANGE)\s*\{([^}]*)\}")
WATER_FILES = ("map_data/provinces.png", "map_data/definition.csv", "map_data/default.map")


def water_classes(text: str) -> dict[str, frozenset[int]]:
    """default.map's water provinces by class: sea_zones, river_provinces, lakes, impassable_seas."""
    out: dict[str, set[int]] = {}
    for kind, form, body in _WATER.findall(re.sub(r"#[^\n]*", "", text)):
        nums = [int(x) for x in body.split()]
        out.setdefault(kind, set()).update(nums if form == "LIST" else range(nums[0], nums[1] + 1) if len(nums) == 2
                                           else ())
    return {k: frozenset(v) for k, v in out.items()}


def map_hashes(game_dir: Path) -> dict[str, str] | None:
    """sha256 of the three map files the water facts are read from, or None when the game has no map."""
    import hashlib
    files = [Path(game_dir) / f for f in WATER_FILES]
    if not all(f.is_file() for f in files):
        return None
    return {f: hashlib.sha256(p.read_bytes()).hexdigest() for f, p in zip(WATER_FILES, files)}


def compute_water(game_dir: Path) -> dict[str, list[int]]:
    """Which land provinces touch water on the map: ``coastal`` (a pixel of map_data/provinces.png 4-adjacent to a
    sea zone's pixel), ``riverside`` (to a river province's), ``lake`` (to a lake's). The game's port triggers are
    ``is_coastal = yes OR is_riverside_province = yes`` (1.21 port_district_trigger, 1.20's tradeport terrain).

    Measured 2026-11-29 (tests/one-offs/thinking/coast-poc/): the 28 port districts of a fresh 1.21 game all fall in
    coastal | riverside, and 299 of the 302 provinces holding a common_tradeport in the 1.20 save v17; the other 3
    (Nimes, Aix, Cammin) are cut off from the sea by provinces the 1.21 map added (13403/13404, 13407, 13456/13457).
    Whether the game counts a lake as coast is not known: no port in either save stands by a lake alone.

    Needs numpy and Pillow, which the package does not depend on; the tool ships the result for the vanilla map
    (game_data/map/), and ``water_neighbours`` computes it only for a map it does not ship."""
    import numpy as np
    from PIL import Image
    game_dir = Path(game_dir)
    cl = water_classes((game_dir / "map_data/default.map").read_text(encoding="utf-8-sig", errors="replace"))
    im = np.asarray(Image.open(game_dir / "map_data/provinces.png").convert("RGB"), dtype=np.uint32)
    key = (im[..., 0] << 16) | (im[..., 1] << 8) | im[..., 2]
    lut = {}
    for line in (game_dir / "map_data/definition.csv").read_text(encoding="utf-8-sig", errors="replace").splitlines():
        p = line.split(";")
        if len(p) >= 4 and p[0].isdigit() and all(x.strip().lstrip("-").isdigit() for x in p[1:4]):
            lut[(int(p[1]) << 16) | (int(p[2]) << 8) | int(p[3])] = int(p[0])
    keys, inv = np.unique(key, return_inverse=True)
    pid = np.array([lut.get(int(k), 0) for k in keys], dtype=np.int32)[inv].reshape(key.shape)
    water = frozenset().union(*cl.values()) if cl else frozenset()
    land = set(np.unique(pid).tolist()) - water - {0}

    def touching(targets: frozenset[int]) -> list[int]:
        if not targets:
            return []
        t = np.isin(pid, np.fromiter(targets, dtype=np.int32))
        hit: set[int] = set()
        for a, b, ta, tb in ((pid[:, :-1], pid[:, 1:], t[:, :-1], t[:, 1:]),
                             (pid[:-1, :], pid[1:, :], t[:-1, :], t[1:, :])):
            hit.update(np.unique(a[tb & ~ta]).tolist())
            hit.update(np.unique(b[ta & ~tb]).tolist())
        return sorted(hit & land)
    return {"coastal": touching(cl.get("sea_zones", frozenset())),
            "riverside": touching(cl.get("river_provinces", frozenset())),
            "lake": touching(cl.get("lakes", frozenset())), "land": sorted(land)}


@lru_cache(maxsize=4)
def water_neighbours(game_dir: Path) -> dict[str, frozenset[int]] | None:
    """The water facts of the game in ``game_dir`` (see compute_water): from the shipped build whose map files have
    the same hashes, else computed when numpy and Pillow are installed, else None (the gates asking it then stay not
    evaluated, as before)."""
    import json

    from . import gamedata
    hashes = map_hashes(Path(game_dir))
    if hashes is None:
        return None
    for build in gamedata.builds("map"):
        f = gamedata.kind_dir("map") / build / "water.json"
        data = json.loads(f.read_text(encoding="utf-8")) if f.is_file() else {}
        if data.get("sha256") == hashes:
            break
    else:
        try:
            data = compute_water(Path(game_dir))
        except ImportError:
            return None
    return {k: frozenset(data[k]) for k in ("coastal", "riverside", "lake", "land")}


@lru_cache(maxsize=4)
def province_terrains(game_dir: Path) -> tuple[dict[int, str], str]:
    """(province -> terrain, the default land terrain) from common/province_terrain (``20=wetlands``;
    ``default_land=plains``); ({}, "") when the game has none."""
    d = Path(game_dir) / "common" / "province_terrain"
    out, default = {}, ""
    for f in sorted(d.glob("*.txt")) if d.is_dir() else []:
        for line in re.sub(r"#[^\n]*", "", f.read_text(encoding="utf-8-sig", errors="replace")).splitlines():
            k, _, v = (x.strip() for x in line.partition("="))
            if k.isdigit() and re.fullmatch(r"\w+", v):          # 01_province_properties.txt's "20 = {" are not terrains
                out[int(k)] = v
            elif k == "default_land" and v:
                default = v
    return out, default


@lru_cache(maxsize=4)
def impassable_provinces(game_dir: Path) -> frozenset[int]:
    """The impassable provinces of the game in ``game_dir`` (its ``game`` folder); empty when it has no map."""
    f = Path(game_dir) / "map_data" / "default.map"
    return parse_impassable(f.read_text(encoding="utf-8-sig", errors="replace")) if f.exists() else frozenset()
