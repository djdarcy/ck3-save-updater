"""The successor review page, v5: one card per OPEN 1.20 building family of the 1.21 successor table, read against the
installed game 1.21.1, for djdarcy to answer in a browser.

Why v5 (the director's brief, 2026-12-04): djdarcy asked that the picks be chosen "more sensitively" than by picture
alone ("This feels like a job of mapping between either icons / items of similar values / similar names and we can go
through the html file together"). Since v4 three things were learned that each card now shows:
  1. the game is 1.21.1, and some buildings need a higher district level than the 1.21.0 reading said
     (notes/testing/2026-12-04__04-14-01__claude_game-1-21-1-what-changed-for-the-updater.md);
  2. which conditions gate a candidate, and whether the tool can evaluate each (_todo/ASSET-CARRY-SET.md: coast,
     culture, neighbouring realm, rite, market owner, production) -- read here from host_rules itself;
  3. food: a grown settlement must be fed, and only some successors make a castle's food (cereals, or meat and fish)
     (notes/testing/2026-12-04__04-28-45__claude_how-a-1-21-market-is-fed-and-what-the-update-can-honestly-supply.md).

Sources, all read-only:
  - the table:    ck3_save_migrator/game_data/successors/vanilla_1.21.0/from_vanilla_1.20.1.2.toml (seen, open)
  - the proposal: private/claude/notes/testing/2026-11-25__22-51-12__claude_proposed-successors-for-the-61-open-
                  building-families.md (its table, its TOML comments, its questions)
  - the asset-carry set: private/claude/_todo/ASSET-CARRY-SET.md and .json (counts measured with the proposal's rows)
  - the installed game (1.21.1): buildings, districts, holdings, scripted triggers, localisation, icons
  - the 1.20.1.2 public files kept in private/data/versions/1.20.1.2_public/game (1.20 effects and names)
The icon handling (DDS flattened onto white, embedded as PNG data URIs; 1.20 pictures under the 1.21 game's
gfx/interface/icons/building_types/old_buildings/) and the definitions walker follow successor_review_v4.py.

The candidates are listed by hand below (CARDS), in the proposal's order, then the buildings the proposal names as
the pictures' choice but does not pick, so a picture never decides alone. Every key is checked against 1.21.1; a key
the game does not define is shown on its card as such.

    python -I -X utf8 tests/one-offs/thinking/successor_review_v5.py [--out-dir DIR] [--stamp STAMP] [--game G]

Writes only <out-dir>/<stamp>__successor-review-v5.html and .json (default out-dir private/claude/review).
"""
from __future__ import annotations

import argparse
import base64
import datetime as _dt
import html
import io
import json
import re
import sys
import tomllib
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT))
from ck3_save_migrator import host_rules as H  # noqa: E402
from ck3_save_migrator.gamediff import entries, tokens  # noqa: E402
from ck3_save_migrator.script_values import script_values  # noqa: E402

GAME = Path(r"E:\SteamLibrary\steamapps\common\Crusader Kings III\game")
OLD_GAME = ROOT / "private/data/versions/1.20.1.2_public/game"
TABLE = ROOT / "ck3_save_migrator/game_data/successors/vanilla_1.21.0/from_vanilla_1.20.1.2.toml"
PROPOSAL = ROOT / ("private/claude/notes/testing/2026-11-25__22-51-12__claude_proposed-successors-for-the-61-open-"
                   "building-families.md")
ASSET_MD = ROOT / "private/claude/_todo/ASSET-CARRY-SET.md"
ASSET_JSON = ROOT / "private/claude/_todo/ASSET-CARRY-SET.json"
ICON_DIR = Path("gfx/interface/icons/building_types")

# ------------------------------------------------------------------------------------------------ the candidates
# family -> [(1.21 building family, district, role, note)]. role: "pick" (the proposal's ordered successors),
# "question" (an option its question names), "picture" (named by the pictures or an earlier review, not picked).
CARDS: dict[str, list[tuple[str, str, str, str]]] = {
    "guild_halls": [
        ("pb_guild", "guild_district", "question",
         "the guild district alone, at the old tier; the carry cannot write a district alone yet (decision 4)"),
        ("day_market", "market_district", "question", "the nearest successor the table can write today"),
        ("guild_hall", "guild_district", "picture", "the 11-19 list's pick; every tier needs district level 4")],
    "hunting_grounds": [
        ("village_hunter", "villages_district", "pick", "same picture"),
        ("manor_hunting_grounds", "manor_houses_district", "pick", "the royal-hunt picture; the fallback")],
    "monastic_schools": [
        ("temple_school", "temple_district", "pick", "same culture learning and prowess bonuses, and piety"),
        ("religious_school", "religious_community_district", "pick", "the fallback outside a temple district"),
        ("clerical_housing", "temple_district", "picture", "same picture (the v3 review's pick)")],
    "barracks": [
        ("mustering_grounds", "military_district", "pick", "levy, by job"),
        ("marcher_garrisons", "border_forts_district", "pick", "the barracks picture, in the border forts"),
        ("castle_garrison", "castle_holding_district", "picture",
         "the v3 review's pick; a holding district, which the carry does not write into (H1)")],
    "curtain_walls": [
        ("outer_walls", "walls_district", "pick", "the fort job"),
        ("gatehouses", "walls_district", "picture", "same picture (the v3 review's pick); no fort level"),
        ("border_bulwarks", "border_forts_district", "picture", "the old picture; every tier needs level 4")],
    "hill_forts": [
        ("ramparts", "walls_district", "pick", "same picture and the fort job"),
        ("castello", "villages_district", "picture", "same picture (the v3 review's pick); contado cultures only")],
    "war_camps": [
        ("warrior_households", "tribal_military_district", "pick", "levy and skirmishers; the old art is unused")],
    "longhouses": [
        ("chiefs_hall", "tribal_economy_prestige_district", "pick", "one of three buildings drawn as a longhouse"),
        ("armed_clans", "tribal_military_district", "picture", "same picture (the v3 review's pick); a pikemen building")],
    "palisades": [
        ("fortified_holds", "tribal_military_district", "pick", "the old picture, fort level and defender advantage"),
        ("palisaded_villages", "border_forts_district", "picture", "also draws the old picture")],
    "market_villages": [
        ("traders_meet", "tribal_economy_prestige_district", "question", "market prices only"),
        ("bartering_markets", "tribal_wanua_district", "picture", "same picture (the v3 review's pick); wanua only")],
    "hill_farms": [
        ("borghi", "walls_district", "question", "the old picture (the v3 review's pick); contado cultures"),
        ("communal_plantations", "villages_district", "question", "the old picture; needs sugar, spice or fruit")],
    "military_camps": [("militia_camps", "military_district", "pick", "the only building that reuses the picture")],
    "watchtowers": [
        ("outer_walls", "walls_district", "pick", "the fort job, in a county capital"),
        ("watchtowers", "border_forts_district", "pick", "the same key, in the border forts")],
    "common_tradeport": [("wharf", "port_district", "pick", "the tradeport picture")],
    "camel_farms": [("camelry_compound", "military_district", "pick", "the only building that reuses the picture")],
    "plantations": [("communal_plantations", "villages_district", "pick", "same name and job; the old art is unused")],
    "regimental_grounds": [
        ("pb_military", "military_district", "question",
         "the military district alone; the carry cannot write a district alone yet (decision 4)"),
        ("mustering_grounds", "military_district", "picture", "the 11-19 list's pick")],
    "peat_quarries": [("turbary_common", "villages_district", "pick", "the only building that reuses the picture")],
    "citadel_shrine": [
        ("martial_cloisters", "mandala_district", "pick", "the shrine's two per-piety men-at-arms effects"),
        ("devaraja_image", "mandala_district", "picture", "the old picture; every tier needs level 4")],
    "idjang_forts": [("idjang_forts", "tribal_wanua_district", "pick", "same key, old picture")],
    "kora_kora_yards": [("kora_kora_yards", "tribal_wanua_district", "pick", "same key, old picture")],
    "water_temples": [("water_temples", "tribal_wanua_district", "pick", "same key, old picture")],
    "stilted_granaries": [("storehouses", "tribal_wanua_district", "question", "the old picture; a capstone")],
    "wantilan": [
        ("wantilan_compound", "tribal_wanua_district", "pick", "same name and picture"),
        ("audience_pavilions", "mandala_district", "picture", "also draws the wantilan picture")],
    "tax_assessor": [
        ("assay_district", "assay_district", "question",
         "the assay district alone: a duchy-capital district drawn with the tax assessor's picture (decision 4)")],
    "breweries": [
        ("processions", "temple_district", "question", "by job"),
        ("roadside_inns", "villages_district", "question", "by picture")],
    "caravanserai": [("caravanserai", "villages_district", "pick", "same key")],
    "horse_pastures": [("horse_archer_paddocks", "military_district", "pick", "the same three effects")],
    "hospices": [("infirmary", "religious_community_district", "pick", "the hospice picture, piety and epidemics")],
    "megalith": [
        ("megalith", "temple_holding_district", "question",
         "same key, in the temple holding's own district, which the carry does not write (H1)")],
    "paddy_fields": [("farming_fields", "villages_district", "pick", "farm output, rice included")],
    "powder_magazine": [("powder_mills", "military_district", "pick", "the old picture, the same gunpowder effects")],
    "sacred_pool": [
        ("sacred_pool", "mandala_district", "pick", "same key"),
        ("sacred_pool", "temple_district", "pick", "same key, the fallback")],
    "scriptorium": [
        ("scriptorium", "temple_district", "pick", "same key"),
        ("scriptorium", "religious_community_district", "pick", "same key, the fallback")],
    "smiths": [("blacksmiths_forge", "villages_district", "question", "by theme")],
    "stables": [
        ("cavalry_stables", "military_district", "pick", "the same job"),
        ("horse_archer_paddocks", "military_district", "picture", "draws the old stables picture")],
    "vihara_halls": [("dharma_halls", "mandala_district", "pick", "the only building that reuses the picture")],
    "warrior_lodges": [
        ("armed_clans", "tribal_military_district", "question", "pikemen"),
        ("warrior_households", "tribal_military_district", "picture",
         "draws the warrior-lodges picture; war camps' pick already")],
    "watermills": [
        ("communal_mill", "villages_district", "pick", "the old picture"),
        ("water_management", "religious_community_district", "picture", "also draws the old picture")],
    "waterworks": [("communal_wells", "urban_housing_district", "pick", "the only building that reuses the picture")],
    "workshops": [("workers_camps", "military_district", "pick", "the same men-at-arms siege value")],
}

# The ten resource-type families: R46 carries them into a resource district where the county has the good.
# family -> (resource district, the proposal's 1.21 counterpart building, a regular-district alternative or None)
RESOURCE = {
    "quarries": ("stone_district", "mortar_workshop", ("guild_builders", "guild_district")),
    "logging_camps": ("forestry_district", "minor_forestry", ("communal_woodland", "villages_district")),
    "orchards": ("fruit_district", "fruit_gardens", None),
    "elephant_pens": ("ivory_district", "military_elephant_compound", ("elephantry_barracks", "military_district")),
    "wind_furnace": ("mine_district", "wind_furnace", None),
    "windmills": ("grain_district", "bran_mill", None),
    "qanats": (None, "qanat_system", None),
    "murex_farm": (None, "murex_fisheries", None),
    "spice_plantation": ("spices_district", "comfit_maker", None),
    "hillside_grazing": (None, "horse_grazing", None),
}
R46_MINOR = {"quarries": "stone_cutters", "logging_camps": "minor_forestry", "orchards": "fruit_gardens",
             "elephant_pens": "ivory_camp"}     # carry_1_21.RESOURCE_FAMILIES, read 2026-12-04

# The ten carried by other rules. family -> (rule, plain line)
OTHER = {
    "royal_forest": ("R45/R48 (duchy capitals)", "kept by key in the ducal residence district"),
    "march": ("R45/R48 (duchy capitals)", "kept by key in the military duchy-capital district"),
    "blacksmiths": ("R45/R48 (duchy capitals)", "kept by key in the military duchy-capital district"),
    "jousting_lists": ("R45/R48 (duchy capitals)", "kept by key in the military duchy-capital district"),
    "temple_in_jerusalem": ("R33/R35 (wonders), once the lookup is fixed",
                            "1.21 keeps it inside the Dome of the Rock district; the wonder lookup misses it (H5)"),
    "great_project_cathedral": ("R33/R35 (wonders)", "kept by key in its own district"),
    "pam_abbey_of_st_gall": ("R33/R35 (wonders)", "kept by key in its own district"),
    "pam_lateran_basilica": ("R33/R35 (wonders)", "kept by key in its own district"),
    "pam_palais_de_papes": ("R33/R35 (wonders)", "kept by key in its own district"),
    "pam_reims_cathedral": ("R33/R35 (wonders)", "kept by key in its own district"),
}

QUESTION_OF = {"guild_halls": 1, "regimental_grounds": 2, "tax_assessor": 3, "market_villages": 4, "hill_farms": 5,
               "stilted_granaries": 6, "breweries": 7, "smiths": 8, "warrior_lodges": 9, "megalith": 10}

# What the proposal (read on 1.21.0.3) said about a candidate's district levels. Its general rule: "usually 1, 2, 3,
# 4, 4", with the exceptions it lists in section 2 and in its table. Compared with 1.21.1 below.
USUAL = (1, 2, 3, 4, 4)
PROPOSAL_LEVELS = {
    "fortified_holds": (2, 2, 3, 4, 4), "infirmary": (2, 2, 3, 4, 4), "kora_kora_yards": (2, 2, 3, 4, 4),
    "communal_mill": (2, 2, 3, 4, 4), "wantilan_compound": (3, 3, 3, 4, 4), "dharma_halls": (3, 3, 3, 4, 4),
    "powder_mills": (3, 3, 3, 4, 4), "marcher_garrisons": (3, 3, 3, 4, 4), "storehouses": (4, 4, 4, 4, 4),
    "devaraja_image": (4, 4, 4, 4, 4), "border_bulwarks": (4, 4, 4, 4, 4), "guild_hall": (4, 4, 4, 4, 4),
    "gatehouses": (2, None, None, None, None), "clerical_housing": (2, None, None, None, None),
    "martial_cloisters": (2, None, None, None, None), "traders_meet": (2, None, None, None, None),
}

# What the proposal said a candidate does (its "lost or gained" cell and its questions), as patterns over the 1.21
# modifier names; each is looked for in every tier of the 1.21.1 definition.
EFFECT_CLAIMS = {
    "day_market": [("commerce tax", r"commerce"), ("prosperity", r"prosperity")],
    "pb_guild": [("artisan tax", r"artisan")],
    "village_hunter": [("meat", r"meat_production"), ("furs", r"furs_production"), ("archer damage", r"archers?_damage"),
                       ("skirmisher damage", r"skirmishers?_damage"), ("woodland tax", r"woodland")],
    "manor_hunting_grounds": [("woodland tax", r"woodland"), ("travel danger", r"danger"), ("furs", r"furs")],
    "temple_school": [("piety", r"piety"), ("learning", r"learning"), ("prowess", r"prowess")],
    "clerical_housing": [("province size", r"size")],
    "mustering_grounds": [("levy", r"levy"), ("reinforcement", r"reinforce"), ("supply", r"supply")],
    "marcher_garrisons": [("garrison", r"garrison")],
    "outer_walls": [("fort level", r"fort_level"), ("garrison", r"garrison"), ("raid time", r"raid")],
    "gatehouses": [("control", r"control"), ("urban tax", r"urban"), ("epidemic resistance", r"epidemic")],
    "ramparts": [("fort level", r"fort_level"), ("garrison", r"garrison")],
    "warrior_households": [("levy", r"levy"), ("skirmisher damage", r"skirmisher")],
    "chiefs_hall": [("men-at-arms control", r"control"), ("tribal tax", r"tribal")],
    "fortified_holds": [("fort level", r"fort_level"), ("defender advantage", r"defender")],
    "traders_meet": [("market prices", r"price")],
    "borghi": [("province size", r"size"), ("commerce tax", r"commerce")],
    "communal_plantations": [("agricultural tax", r"agricultur"), ("sugar, spice or fruit", r"(sugar|spices|fruit)_production")],
    "militia_camps": [("levy", r"levy"), ("reinforcement", r"reinforce"), ("skirmisher damage", r"skirmisher"),
                      ("pursuit", r"pursuit")],
    "watchtowers": [("raid time", r"raid"), ("archers", r"archer"), ("levy", r"levy")],
    "wharf": [("province size", r"size")],
    "camelry_compound": [("camel cavalry", r"camel")],
    "pb_military": [("levy", r"levy"), ("men-at-arms damage", r"damage"), ("toughness", r"toughness")],
    "turbary_common": [("woodland tax", r"woodland"), ("build cost", r"build|cost")],
    "martial_cloisters": [("men-at-arms damage", r"damage"), ("toughness", r"toughness")],
    "devaraja_image": [("dynasty prestige", r"prestige"), ("religious tax", r"religious")],
    "idjang_forts": [("fort level", r"fort_level"), ("archers", r"archer")],
    "kora_kora_yards": [("naval speed", r"naval|embark|movement"),
                        ("raid speed (it called the yards 'the same job', and the 1.20 yards gave raid speed)", r"raid")],
    "water_temples": [("piety", r"piety"), ("barter goods", r"barter")],
    "storehouses": [("tribal tax", r"tribal"), ("province size", r"size")],
    "wantilan_compound": [("prestige", r"prestige"), ("vassal limit", r"vassal_limit")],
    "processions": [("prosperity", r"prosperity"), ("opinion", r"opinion")],
    "roadside_inns": [("civic tax", r"civic"), ("travel danger", r"danger")],
    "caravanserai": [("commerce tax", r"commerce"), ("province size", r"size"), ("travel danger", r"danger")],
    "horse_archer_paddocks": [("movement speed", r"movement_speed"), ("raiding movement", r"raid"),
                              ("horse archers", r"archer_cavalry|horse_archer")],
    "infirmary": [("piety", r"piety"), ("epidemic resistance", r"epidemic")],
    "farming_fields": [("rice", r"rice_production"), ("grain or millet", r"(grain|millet)_production")],
    "powder_mills": [("gunpowder", r"gunpowder|bombard|siege")],
    "sacred_pool": [("piety", r"piety"),
                    ("opinion (it called the pool 'the same job', and the 1.20 pool gave opinion)", r"opinion")],
    "scriptorium": [("religious tax", r"religious"), ("control", r"control")],
    "blacksmiths_forge": [("artisan tax", r"artisan")],
    "cavalry_stables": [("movement speed", r"movement_speed"), ("travel speed", r"travel"),
                        ("light cavalry", r"light_cavalry")],
    "dharma_halls": [("piety", r"piety")],
    "armed_clans": [("pikemen", r"pike")],
    "communal_mill": [("prosperity", r"prosperity"), ("agricultural tax", r"agricultur")],
    "communal_wells": [("province size", r"size")],
    "workers_camps": [("siege value", r"siege"), ("mining tax", r"mining")],
    "elephantry_barracks": [("elephant cavalry", r"elephant")],
}

# Counts from the asset-carry set that its JSON cells do not carry: the log line of 2026-11-29 14:51 (after G1, the
# border-forts gate, was built) and the pre-G1 cells, which give the split between the first and second successor.
COUNT_OVERRIDES = {
    "barracks": {"written": 663, "refused": 182, "first": 532, "second": 131,
                 "why": "the border-forts gate itself (G1, built 0.6.184)"},
    "watchtowers": {"written": 286, "refused": 9, "first": 276, "second": 10,
                    "why": "the border-forts gate itself (G1, built 0.6.184)"},
}

FOOD_GOODS = {"grain": "cereals", "millet": "cereals", "rice": "cereals", "meat": "meat", "fish": "meat (fish)"}


# --------------------------------------------------------------------------------------------- small helpers
def fam(k: str) -> str:
    return re.sub(r"_\d+$", "", k)


def tier(k: str) -> int:
    m = re.search(r"_(\d+)$", k)
    return int(m.group(1)) if m else 0


def esc(s) -> str:
    return html.escape(str(s if s is not None else ""))


def num(x: float) -> str:
    return f"{x:g}"


def icon_png(path: Path | None, size: int = 64) -> str:
    """A DDS flattened onto white, as an embedded PNG (successor_review_v4.icon_png); "" when missing."""
    if not path or not path.is_file():
        return ""
    from PIL import Image
    im = Image.open(path).convert("RGBA")
    bg = Image.new("RGBA", im.size, (255, 255, 255, 255))
    bg.alpha_composite(im)
    buf = io.BytesIO()
    bg.convert("RGB").resize((size, size)).save(buf, format="PNG")
    return "data:image/png;base64," + base64.b64encode(buf.getvalue()).decode()


# ------------------------------------------------------------------------------------- building definitions
SKIP_BLOCKS = {"asset", "assets", "flag", "ai_value", "is_enabled", "can_construct", "can_construct_potential",
               "can_construct_showing_failures_only", "cost", "on_complete", "effect_desc", "fallback"}
SKIP_TOP = {"next_building", "cost_gold", "cost_prestige", "cost_piety", "cost_influence", "construction_time",
            "type_icon", "district_level_requirement", "show_disabled", "type", "is_graphical_background",
            "building_slots_for_host_district", "effect_desc", "asset", "is_enabled", "can_construct",
            "economic_building", "base_building_slots", "unlocked_by", "flag"}
CONDITIONS = {"parameter", "not_parameter", "trade_good", "terrain", "is_coastal", "is_riverside", "has_trait",
              "government_has_flag", "culture", "faith", "always", "trade_good_category"}


def definitions(game: Path) -> dict[str, dict]:
    """building key -> {icon, blocks: [(block, conds, effects)], needs: [(good, fills)], file}, @variables resolved."""
    out: dict[str, dict] = {}
    for f in sorted((game / "common" / "buildings").rglob("*.txt")):
        raw = f.read_bytes()
        t = tokens(raw)
        vars_ = {m.group(1): m.group(2) for m in re.finditer(rb"^\s*(@[\w]+)\s*=\s*(-?[\d.]+)", raw, re.M)}

        def val(b: bytes) -> str:
            return vars_.get(b, b).decode("utf-8", "replace").strip('"')

        for key, v, j in entries(t):
            if t[v] != b"{":
                continue
            name = key.decode("utf-8", "replace")
            if name.startswith("@"):
                continue
            rec = {"icon": None, "blocks": [], "needs": [], "file": f.relative_to(game).as_posix()}

            def walk(s, e, block):
                conds, effs = [], []
                for k, vv, jj in entries(t, s, e):
                    kk = k.decode("utf-8", "replace")
                    if t[vv] == b"{":
                        if kk in SKIP_BLOCKS:
                            continue
                        if kk == "trade_good_need":
                            fl = {k2.decode(): val(t[v2]) for k2, v2, _ in entries(t, vv + 1, jj) if t[v2] != b"{"}
                            rec["needs"].append((fl.get("trade_good_category", fl.get("trade_good", "?")),
                                                 fl.get("can_be_filled_multiple_times", "1")))
                            continue
                        walk(vv + 1, jj, kk)
                    elif kk == "type_icon" and not block:
                        rec["icon"] = val(t[vv])
                    elif not block:
                        if kk not in SKIP_TOP:
                            effs.append((kk, val(t[vv])))
                    elif kk in CONDITIONS:
                        conds.append((kk, val(t[vv])))
                    else:
                        effs.append((kk, val(t[vv])))
                if effs and (not block or block.endswith("modifier")):
                    rec["blocks"].append((block or "building", conds, effs))
            walk(v + 1, j, "")
            out[name] = rec
    return out


def localisation(game: Path) -> dict[str, str]:
    """key -> text, from localization/english, with $refs$ resolved and formatting removed."""
    loc: dict[str, str] = {}
    for f in sorted((game / "localization" / "english").rglob("*.yml")):
        for line in f.read_text(encoding="utf-8-sig", errors="replace").splitlines():
            m = re.match(r'^\s+([\w.\-]+):\d*\s+"(.*)"\s*$', line)
            if m:
                loc.setdefault(m.group(1), m.group(2))

    def clean(s: str, depth: int = 0) -> str:
        if depth < 5:
            s = re.sub(r"\$([\w.\-]+)\$", lambda m: clean(loc[m.group(1)], depth + 1) if m.group(1) in loc
                       else m.group(0), s)
        s = re.sub(r"#\w+ ?|#!", "", s)
        return s.strip()
    return {k: clean(v) for k, v in loc.items()}


# --------------------------------------------------------------------------------------- plain words for effects
def plain_effect(k: str, v: str, sv: dict) -> str:
    x = sv.get(v)
    if x is None:
        try:
            x = float(v)
        except ValueError:
            return f"{k.replace('_', ' ')} {v}"
    m = re.fullmatch(r"trade_good_(\w+?)_production_(add|mult)", k)
    if m:
        return (f"makes {num(x)} {m.group(1)}" if m.group(2) == "add"
                else f"{m.group(1)} output {'+' if x >= 0 else ''}{num(round(x * 100, 1))}%")
    words = re.sub(r"^monthly_", "", k)
    if words.endswith("_mult"):
        return f"{words[:-5].replace('_', ' ')} {'+' if x >= 0 else ''}{num(round(x * 100, 1))}%"
    if words.endswith("_add"):
        words = words[:-4]
    return f"{words.replace('_', ' ')} {'+' if x >= 0 else ''}{num(round(x, 3))}"


def plain_cond(block: str, conds: list) -> str:
    out = []
    for k, v in conds:
        if k == "trade_good":
            out.append(f"where the county can grow {v.removeprefix('trade_good_')}")
        elif k == "not_parameter":
            out.append("not for " + v.removeprefix("government_is_").replace("_", " "))
        elif k == "parameter":
            out.append(("for " + v.removeprefix("government_is_")) if "government" in block or v.startswith(
                "government") else f"with culture parameter {v}")
        elif k == "terrain":
            out.append(f"on {v}")
        else:
            out.append(f"{k} {v}")
    if not conds and block not in ("building", "province_modifier", "county_modifier", "character_modifier"):
        out.append(block.replace("_modifier", "").replace("_", " "))
    return ", ".join(out)


def plain_line(rec: dict | None, sv: dict, limit: int = 6) -> str:
    if not rec:
        return "(not defined)"
    plain, cond = [], []
    for block, conds, effs in rec["blocks"]:
        c = plain_cond(block, conds)
        for k, v in effs:
            if re.search(r"_(sell|buy)_price", k) or block == "market_modifier":
                continue                 # every 1.21 building nudges a few market prices; kept in "all effects"
            (cond if c else plain).append(plain_effect(k, v, sv) + (f" ({c})" if c else ""))
    items = plain[:limit] + cond[:max(2, limit - len(plain[:limit]))]
    more = len(plain) + len(cond) - len(items)
    return "; ".join(items) + (f"; and {more} more" if more > 0 else "") if items else "no effects of its own"


def all_effects(rec: dict | None, sv: dict) -> list[str]:
    if not rec:
        return []
    out = []
    for block, conds, effs in rec["blocks"]:
        c = plain_cond(block, conds)
        out += [plain_effect(k, v, sv) + (f" ({c})" if c else "") for k, v in effs]
    if rec["needs"]:
        out.append("needs: " + ", ".join(f"{g.removeprefix('trade_good_')} x{n}" for g, n in rec["needs"]))
    return out


def food(rec: dict | None, sv: dict) -> list[dict]:
    """Castle food a definition makes: [{good, kind, amount, where}] (cereals = grain, millet, rice; meat = meat, fish)."""
    out = []
    for block, conds, effs in (rec or {}).get("blocks", []):
        for k, v in effs:
            m = re.fullmatch(r"trade_good_(grain|millet|rice|meat|fish)_production_add", k)
            if m:
                x = sv.get(v)
                if x is None:
                    try:
                        x = float(v)
                    except ValueError:
                        x = None
                out.append({"good": m.group(1), "kind": FOOD_GOODS[m.group(1)], "amount": x,
                            "where": plain_cond(block, conds)})
    return out


# ------------------------------------------------------------------------------------------------ the gates
STRUCT = {"AND", "OR", "NOT", "NOR", "custom_tooltip", "trigger_if", "trigger_else_if", "trigger_else", "limit"}
SCOPES = {"county": "county", "culture": "culture", "scope:holder": "holder", "holder": "holder",
          "county.holder": "holder", "scope:holder.culture": "holder_culture",
          "county.holder.culture": "holder_culture", "holder.culture": "holder_culture"}
FULL = H.Place(True, "castle_holding", frozenset({"grain"}), government_flags=frozenset({"government_is_feudal"}),
               main_building="castle_01", buildings=frozenset(), innovations=frozenset(), duchy_capital=True,
               coastal=True, riverside=False, culture_parameters=frozenset(), holder_culture_parameters=frozenset(),
               terrain="plains", top_capital_county=False, realm_border=True)


def leaves(items, rules, scope="province", depth=0):
    """(key, value, scope) for each leaf condition, scripted triggers expanded, scopes followed as _eval follows them."""
    for key, val in items:
        if isinstance(val, list):
            if key in STRUCT:
                yield from leaves(val, rules, scope, depth)
            elif scope == "province" and key in SCOPES:
                yield from leaves(val, rules, SCOPES[key], depth)
            elif scope == "holder" and key == "culture":
                yield from leaves(val, rules, "holder_culture", depth)
            elif key in rules.triggers and depth < 4:
                body = rules.triggers[key]
                for p, v in val:
                    if isinstance(v, str):
                        body = body.replace(f"${p}$", v)
                yield from leaves(H._parse(body), rules, scope, depth + 1)
            else:
                yield key, val, scope
        elif key in rules.triggers and val in ("yes", "no") and depth < 4:
            yield from leaves(H._parse(rules.triggers[key]), rules, scope, depth + 1)
        elif key in ("text", "desc", "always") or key in ("<", ">", "<=", ">="):
            continue
        else:
            yield key, val, scope


def kind_of(key: str, val) -> str:
    txt = key + " " + json.dumps(val, default=str)
    if key in ("has_building_or_higher", "has_building") and isinstance(val, str):
        if re.fullmatch(r"(castle|city|temple|temple_citadel|tribe|nomad\w*|herder\w*)_0?\d", val):
            return "holding level"
        if val.startswith("pb_"):
            return "its district's level"
    if "trade_market" in txt:
        return "market owner"
    if "production_of" in txt:
        return "production in the market"
    if key in ("rite", "faith", "religion") or "rite_" in txt or "doctrine" in txt or "faith" in key:
        return "rite or faith"
    return {"has_cultural_parameter": "culture", "is_coastal": "coast or river", "is_riverside_province": "coast or river",
            "any_neighboring_county": "neighbouring realm", "this": "neighbouring realm",
            "government_has_flag": "government", "has_innovation": "innovation", "terrain": "terrain",
            "is_county_capital": "county capital", "has_potential_for_trade_good": "the county's goods",
            "has_building_or_higher": "another building", "has_building": "another building",
            "has_holding_type": "holding type", "holding_is_city": "holding type",
            "can_have_duchy_capital_building_trigger": "duchy capital"}.get(key, f"other condition: {key}")


def detail_of(key: str, val) -> str:
    if isinstance(val, str):
        return val.rsplit(":", 1)[-1].removeprefix("trade_good_")
    if isinstance(val, tuple):
        return f"{val[0]} {val[1]}"
    return ""


def gates(rules, keys: list[str], district: str) -> list[dict]:
    """The gates of a building line (its tiers 1 and 2, the tiers the campaign holds) and of its district."""
    acc: dict[str, dict] = {}

    def add(text: str, where: str):
        for key, val, scope in leaves(H._parse(text), rules):
            k = kind_of(key, val)
            ok = H._eval([(key, val)], FULL, rules, 0, scope)
            a = acc.setdefault(k, {"kind": k, "details": set(), "checks": True, "where": set()})
            d = detail_of(key, val)
            if d and d not in ("yes", "no"):
                a["details"].add(d)
            if ok is None:
                a["checks"] = False
            a["where"].add(where)

    for k in keys[:2]:
        for table, label in ((rules.b_enabled, "building"), (rules.b_potential, "building"),
                             (rules.b_failures, "building"), (rules.b_construct, "building")):
            if k in table:
                add(table[k], "building" + ("" if tier(k) <= 1 else f" (tier {tier(k)})"))
    d = rules.districts.get(district)
    if d is not None:
        for text in (d.enabled, d.potential):
            if text:
                add(text, "district")
    for a in acc.values():                       # "building" already covers its tier-2 copy of the same gate
        if "building" in a["where"]:
            a["where"] = {w for w in a["where"] if not w.startswith("building (")}
    return [{"kind": a["kind"], "details": sorted(a["details"]), "tool_checks": a["checks"],
             "where": sorted(a["where"])} for a in sorted(acc.values(), key=lambda a: (a["checks"], a["kind"]))]


# ------------------------------------------------------------------------------------------------- the proposal
def proposal_rows(text: str) -> dict[str, dict]:
    rows = {}
    for line in text.splitlines():
        if not line.startswith("| ") or line.startswith("| family") or line.startswith("|---"):
            continue
        # split on every pipe: an empty cell reads "| |", which a split on " | " would merge into its neighbour
        cells = [c.strip() for c in line.strip().strip("|").split("|")]
        if len(cells) != 9 or not re.fullmatch(r"[a-z_]+", cells[0]):
            continue
        cells = [c.replace("`", "") for c in cells]
        rows[cells[0]] = {"seen": cells[1], "did": cells[2], "icons": cells[3], "successors_text": cells[4],
                          "confidence": cells[5], "lost": cells[6], "needs": cells[7], "evidence": cells[8]}
    return rows


def proposal_reasons(text: str) -> dict[str, str]:
    """family -> the comment on its row in the proposal's TOML (section 3): 'high: the old picture ...'."""
    return {m.group(1): m.group(2).strip() for m in re.finditer(r"^\[families\.(\w+)\]\s+#\s*(.+)$", text, re.M)}


def proposal_questions(text: str) -> dict[int, str]:
    sec = text.split("**Questions for the rows not in the TOML", 1)[-1].split("## 4.", 1)[0]
    return {int(m.group(1)): m.group(2).strip() for m in re.finditer(r"^(\d+)\. (.+)$", sec, re.M)}


def v17_tiers(did: str) -> dict[int, int]:
    return {int(a): int(b) for a, b in re.findall(r"\bt(\d) (\d+)", did)}


# ------------------------------------------------------------------------------------- the asset-carry set's counts
def asset_counts() -> tuple[dict[str, int], dict[str, dict]]:
    """(family -> buildings on the route golden, family -> {written, culture_locked, refused, why})."""
    md = ASSET_MD.read_text(encoding="utf-8")
    golden = {}
    for line in md.splitlines():
        if line.startswith("| E.") or line.startswith("| F.") or line.startswith("| D.") or line.startswith("| B."):
            cell = line.split("|")[2]
            for f, n in re.findall(r"\b([a-z_]+) ([\d,]+)\b", cell):
                golden.setdefault(f, int(n.replace(",", "")))
    cells = {}
    for c in json.loads(ASSET_JSON.read_text(encoding="utf-8"))["cells"]:
        m = re.search(r"with the proposal's row: (\d+) written, (\d+) kept though culture-locked, (\d+) refused \((.*)\)",
                      c.get("note", ""))
        if m:
            cells[c["values"]["family"]] = {"written": int(m.group(1)), "culture_locked": int(m.group(2)),
                                            "refused": int(m.group(3)), "why": m.group(4)}
    return golden, cells


# ------------------------------------------------------------------------------------------------------- build
def build(game: Path, stamp: str) -> dict:
    rules = H.load(str(game))
    new_defs, old_defs = definitions(game), definitions(OLD_GAME)
    sv_new = {k: v for k, v in script_values(game).items()}
    sv_old = {k: v for k, v in script_values(OLD_GAME).items()}
    loc_new, loc_old = localisation(game), localisation(OLD_GAME)
    table = tomllib.loads(TABLE.read_text(encoding="utf-8"))["families"]
    ptext = PROPOSAL.read_text(encoding="utf-8")
    prop, reasons, questions = proposal_rows(ptext), proposal_reasons(ptext), proposal_questions(ptext)
    golden, measured = asset_counts()

    by_fam_new, by_fam_old = defaultdict(list), defaultdict(list)
    for k in rules.buildings:
        by_fam_new[fam(k)].append(k)
    for k in old_defs:
        by_fam_old[fam(k)].append(k)
    for d in (by_fam_new, by_fam_old):
        for f in d:
            d[f].sort(key=tier)
    icons_root = game / ICON_DIR
    by_name = defaultdict(list)
    for p in icons_root.rglob("*.dds"):
        by_name[p.stem].append(p)

    def new_icon(keys: list[str]) -> str:
        for k in keys:
            ic = (new_defs.get(k) or {}).get("icon")
            if ic:
                p = icons_root / ic
                if p.suffix != ".dds" or not p.is_file():
                    c = [q for q in by_name.get(Path(ic).stem, []) if q.parent.name != "old_buildings"] or \
                        by_name.get(Path(ic).stem, [])
                    p = c[0] if c else None
                return icon_png(p)
        return ""

    def old_icon(f: str) -> tuple[str, str]:
        ic = next((old_defs[k]["icon"] for k in by_fam_old.get(f, []) if old_defs[k]["icon"]), None)
        stems = []
        if ic:
            stems.append(re.sub(r"^icon_(?:building|structure)_", "", Path(ic).stem))
        stems += [f, f.rstrip("s")]
        for s in stems:
            p = icons_root / "old_buildings" / (s + ".dds")
            if p.is_file():
                return icon_png(p), p.relative_to(game).as_posix()
        # a 1.20 building with no type_icon of its own (megalith, tax_assessor): the picture of its key elsewhere
        for s in stems:
            for p in by_name.get(s, []):
                return icon_png(p), p.relative_to(game).as_posix()
        return "", ""

    def old_name(f: str) -> str:
        k1 = by_fam_old[f][0] if by_fam_old.get(f) else f + "_01"
        return loc_old.get(f"building_type_{k1}") or loc_old.get(f"building_{k1}") or f.replace("_", " ")

    def new_name(f: str) -> str:
        ks = by_fam_new.get(f, [])
        k1 = ks[0] if ks else f
        return (loc_new.get(f"building_type_{k1}") or loc_new.get(f"building_{k1}") or loc_new.get(f)
                or f.replace("_", " "))

    def hosts_of(district: str) -> list[str]:
        return sorted(h.replace("_holding", "") for h, (names, _) in rules.holdings.items() if district in names)

    def candidate(b: str, d: str, role: str, note: str, old_tiers: dict[int, int]) -> dict:
        keys = by_fam_new.get(b, [])
        defined = bool(keys)
        dist = rules.districts.get(d)
        in_line = bool(dist) and any(fam(x) == b for x in dist.buildings)
        levels = [rules.level_req.get(k, 1) for k in keys]
        rec1, rect = (new_defs.get(keys[0]), new_defs.get(keys[-1])) if keys else (None, None)
        top = tier(keys[-1]) if keys else 0
        mapping = []
        for t, n in sorted(old_tiers.items()):
            nt = min(t, top) if top else None
            mapping.append({"old_tier": t, "count": n, "new_tier": nt,
                            "district_level": levels[nt - 1] if nt and nt <= len(levels) else None})
        g = gates(rules, keys, d) if defined else []
        claims = PROPOSAL_LEVELS.get(b)
        differs = []
        said = claims or USUAL
        for i, (s, l) in enumerate(zip(said, levels) if not (b.startswith("pb_") or b == d) else []):
            if s is not None and s != l:
                differs.append(f"district levels: the proposal {'said' if claims else 'implied (its usual ladder)'} "
                               f"{'/'.join(str(x) for x in said if x is not None)}; 1.21.1 says "
                               f"{'/'.join(str(x) for x in levels)}")
                break
        eff_keys = " ".join(k for x in keys for _, _, effs in new_defs.get(x, {}).get("blocks", []) for k, _ in effs)
        for label, pat in EFFECT_CLAIMS.get(b, []):
            if not re.search(pat, eff_keys):
                differs.append(f"the proposal named {label}; no such effect in 1.21.1's definition")
        f1, ft = food(rec1, sv_new), food(rect, sv_new)
        return {
            "key": f"{b}@{d}", "building": b, "district": d, "role": role, "note": note,
            "district_alone": b.startswith("pb_") or b == d,
            "defined": defined, "district_defined": dist is not None, "in_district_line": in_line,
            "name": new_name(b), "district_name": loc_new.get(d, d.replace("_", " ")),
            "district_kind": dist.kind if dist else None,
            "district_on": hosts_of(d) if dist else [],
            "district_unlocked_by": dist.unlocked_by if dist else None,
            "tiers": len(keys), "levels": levels, "mapping": mapping, "gates": g,
            "food_tier1": f1, "food_top": ft, "plain": plain_line(rec1, sv_new),
            "effects_tier1": all_effects(rec1, sv_new), "effects_top": all_effects(rect, sv_new),
            "top_key": keys[-1] if keys else None, "file": (new_defs.get(keys[0]) or {}).get("file") if keys else None,
            "differs": differs, "icon": new_icon(keys) if keys else "",
        }

    def old_block(f: str) -> dict:
        p = prop.get(f, {})
        ks = by_fam_old.get(f, [])
        ic, icp = old_icon(f)
        return {"family": f, "name": old_name(f), "seen": int(table.get(f, {}).get("seen", 0)),
                "route_golden": golden.get(f), "did": p.get("did", ""), "tiers_1_20": len(ks),
                "v17_tiers": v17_tiers(p.get("did", "")), "icon": ic, "icon_file": icp,
                "effects_tier1_1_20": all_effects(old_defs.get(ks[0]) if ks else None, sv_old)}

    open_fams = [f for f, r in table.items() if not r.get("successors")]
    cards = []
    for f in open_fams:
        if f in RESOURCE or f in OTHER:
            continue
        if f not in CARDS:
            raise SystemExit(f"open family {f} has no card spec")
        o = old_block(f)
        p = prop.get(f, {})
        cands = [candidate(b, d, r, n, o["v17_tiers"] or {1: 0}) for b, d, r, n in CARDS[f]]
        picks = [c for c in cands if c["role"] == "pick"]
        q = QUESTION_OF.get(f)
        conf = (p.get("confidence", "") or "").split()[0].strip(",") if p.get("confidence") else ""
        icons_cell = p.get("icons", "")
        disagree = bool(re.search(r"Disagrees|not the pick", icons_cell))
        cnt = dict(measured.get(f, {}))
        cnt.update(COUNT_OVERRIDES.get(f, {}))
        rg = golden.get(f)
        if cnt and rg is not None:
            cnt["not_placed_other"] = max(0, rg - cnt["written"] - cnt["refused"])
        cards.append({
            **o, "group": "card", "confidence": conf, "confidence_text": p.get("confidence", ""),
            "question": q, "question_text": questions.get(q, "") if q else "",
            "pick": picks[0]["key"] if picks else None,
            "reason": reasons.get(f, ""), "icons_evidence": icons_cell, "effects_evidence": p.get("lost", ""),
            "needs": p.get("needs", ""), "pictures_and_effects_disagree": disagree,
            "counts": cnt, "candidates": cands,
            "food_any": any(c["food_tier1"] or c["food_top"] for c in cands),
            "gate_unchecked_any": any(not g["tool_checks"] for c in cands for g in c["gates"]),
            "undefined": [c["key"] for c in cands if not c["defined"] or not c["in_district_line"]],
        })
    cards.sort(key=lambda c: (-c["seen"], c["family"]))

    resource = []
    for f, (dk, b, alt) in RESOURCE.items():
        o = old_block(f)
        cb = by_fam_new.get(b, [])
        minor = R46_MINOR.get(f)
        mk = by_fam_new.get(minor, []) if minor else []
        dist = rules.districts.get(dk) if dk else None
        prim = by_fam_new.get(fam(dist.primary), []) if dist and dist.primary else []
        resource.append({
            **o, "group": "resource", "district": dk, "district_name": loc_new.get(dk, dk) if dk else None,
            "district_levels": len(prim), "r46_carries": f in R46_MINOR,
            "district_icon": new_icon(prim) if prim else "",
            "counterpart": b, "counterpart_name": new_name(b), "counterpart_defined": bool(cb),
            "counterpart_levels": [rules.level_req.get(k, 1) for k in cb],
            "counterpart_hosts": sorted(d for d, x in rules.districts.items() if any(fam(y) == b for y in x.buildings))[:8],
            "counterpart_icon": new_icon(cb) if cb else "", "counterpart_plain": plain_line(new_defs.get(cb[0]) if cb else None, sv_new),
            "r46_minor": minor, "r46_minor_name": new_name(minor) if minor else None,
            "r46_minor_levels": [rules.level_req.get(k, 1) for k in mk],
            "regular_alternative": candidate(alt[0], alt[1], "question", "a regular-district row (question 11)",
                                             o["v17_tiers"] or {1: 0}) if alt else None,
            "proposal": prop.get(f, {}),
        })
    resource.sort(key=lambda c: (-c["seen"], c["family"]))

    other = []
    for f, (rule, line) in OTHER.items():
        o = old_block(f)
        ks = by_fam_new.get(f, [])
        where = sorted(d for d, x in rules.districts.items() if any(fam(y) == f for y in x.buildings))
        wonder = rules.wonder_district(ks[0])[0] if ks and "wonders" in rule else None
        other.append({**o, "group": "other", "rule": rule, "line": line, "defined_1_21_1": bool(ks),
                      "keys_1_21_1": ks[:3], "districts_1_21_1": where, "proposal": prop.get(f, {}),
                      "wonder_lookup_finds": (wonder is not None) if "wonders" in rule else None})
    other.sort(key=lambda c: (-c["seen"], c["family"]))

    return {"page": f"successor-review-v5-{stamp}", "stamp": stamp,
            "game": str(game), "game_version": (game.parent / "launcher" / "launcher-settings.json").name,
            "sources": {"table": str(TABLE.relative_to(ROOT)), "proposal": PROPOSAL.name,
                        "asset_set": str(ASSET_MD.relative_to(ROOT)), "old_game": str(OLD_GAME.relative_to(ROOT))},
            "questions": questions, "cards": cards, "resource": resource, "other": other}


# ------------------------------------------------------------------------------------------------------- render
def strip_icons(d):
    if isinstance(d, dict):
        return {k: strip_icons(v) for k, v in d.items() if not (isinstance(k, str) and k.endswith("icon"))}
    if isinstance(d, list):
        return [strip_icons(x) for x in d]
    return d


def lv(levels: list) -> str:
    return " / ".join(str(x) for x in levels) if levels else "-"


def gate_html(g: dict) -> str:
    det = f" ({esc(', '.join(g['details'][:5]))}{', ...' if len(g['details']) > 5 else ''})" if g["details"] else ""
    where = "" if g["where"] == ["building"] else f" <span class=dim>[{esc(', '.join(g['where']))}]</span>"
    tag = ("<span class=ok>the tool checks this</span>" if g["tool_checks"]
           else "<span class=no>the tool cannot check this yet</span>")
    extra = ""
    if g["kind"] == "culture" and g["tool_checks"]:
        extra = " <span class=dim>(under grow, a building refused only for culture is kept anyway and named)</span>"
    return f"<li><b>{esc(g['kind'])}</b>{det}{where}: {tag}{extra}</li>"


def food_html(c: dict) -> str:
    f1, ft = c["food_tier1"], c["food_top"]
    if not f1 and not ft:
        return "<span class=dim>Castle food: none (makes no cereals, meat or fish).</span>"
    parts = []
    for label, fl in (("level 1", f1), ("top tier", ft)):
        if fl:
            parts.append(f"{label}: " + ", ".join(
                f"{num(x['amount']) if x['amount'] is not None else '?'} {x['good']} ({x['kind']})"
                + (f" {x['where']}" if x["where"] else "") for x in fl))
    return "<span class=food>Castle food: " + esc("; ".join(parts)) + "</span>"


def mapping_html(c: dict) -> str:
    if not c["mapping"] or not c["tiers"]:
        return ""
    if c["district_alone"]:
        return "<span class=dim>A district's own building: its level is the district's level.</span>"
    rows = ", ".join(f"old tier {m['old_tier']}" + (f" ({m['count']:,})" if m["count"] else "")
                     + f" &rarr; tier {m['new_tier']} (district level {m['district_level']})" for m in c["mapping"])
    return f"Your tiers would map: {rows}."


def cand_html(i: int, c: dict, card: dict) -> str:
    role = {"pick": "the proposal's order", "question": "an option the proposal's question names",
            "picture": "named by the pictures, not picked"}[c["role"]]
    picks = [x for x in card["candidates"] if x["role"] == "pick"]
    if c["role"] == "pick":
        n = picks.index(c) + 1
        role = "the proposal's pick" if n == 1 else f"the proposal's fallback {n - 1} (used when the ones above are refused)"
    warn = ""
    if not c["defined"]:
        warn = "<div class=no><b>Not defined in 1.21.1.</b> The game has no building of this key.</div>"
    elif not c["in_district_line"]:
        warn = f"<div class=no><b>{esc(c['district'])} does not list this building in 1.21.1.</b></div>"
    alone = (" <span class=badge>a district alone: the carry cannot write this yet (decision 4)</span>"
             if c["district_alone"] else "")
    hold = (" <span class=badge>a holding district: the carry does not write into it (H1)</span>"
            if c["district_kind"] == "holding" else "")
    prereq = (f"; needs the {esc(c['district_unlocked_by'].replace('_', ' '))} first (the tool keeps it without, "
              "as the game does at load)" if c["district_unlocked_by"] else "")
    gl = "".join(gate_html(g) for g in c["gates"]) or "<li>nothing else</li>"
    level_li = ("" if c["district_alone"] else
                f"<li><b>district level</b> ({esc(lv(c['levels']))}): <span class=ok>the tool checks this</span> "
                "<span class=dim>(and today raises the district to it; decision 3 is open)</span></li>")
    differs = ("<div class=diff><b>Differs from the proposal's 1.21.0 reading:</b><ul>"
               + "".join(f"<li>{esc(x)}</li>" for x in c["differs"]) + "</ul></div>") if c["differs"] else ""
    det = ""
    if c["effects_tier1"]:
        det = (f"<details><summary>all effects</summary><div class=eff><b>level 1</b>: {esc('; '.join(c['effects_tier1']))}"
               f"<br><b>top tier ({esc(c['top_key'])})</b>: {esc('; '.join(c['effects_top']))}"
               f"<br><span class=dim>defined in {esc(c['file'])}</span></div></details>")
    pick = " pick" if card["pick"] == c["key"] else ""
    return f"""<label class="opt{pick}"><input type=radio name="r{i}" value="{esc(c['key'])}">
<img src="{c['icon']}" alt=""><div class=cand>
<div><b>{esc(c['name'])}</b> <code>{esc(c['building'])}</code> <span class=role>{esc(role)}</span>{alone}{hold}</div>
<div class=dim>in the {esc(c['district_name'])} <code>{esc(c['district'])}</code>, which stands on {esc(', '.join(c['district_on']) or '-')}{prereq}. {esc(c['note'][:1].upper() + c['note'][1:])}.</div>
{warn}<div>In 1.21.1, level 1: {esc(c['plain'])}.</div>
<div>{food_html(c)}</div>
<div>Levels: {c['tiers']} tiers; district level per tier {esc(lv(c['levels']))}. {mapping_html(c)}</div>
<div>What gates it:<ul class=gates>{level_li}{gl}</ul></div>
{differs}{det}</div></label>"""


def counts_html(card: dict) -> str:
    c = card["counts"]
    rg = card["route_golden"]
    if card["seen"] == 0 and not rg:
        return "<p class=cnt>None in your campaign, so nothing to count.</p>"
    if not c:
        return (f"<p class=cnt>No row was measured, because the proposal makes no pick. Today all "
                f"{card['seen']:,} would be named as not carried.</p>")
    s = (f"<p class=cnt>Measured with the proposal's rows on the route golden ({rg:,} of this family there; "
         f"{card['seen']:,} in v17): <b>{c['written']:,} carried</b>")
    if "first" in c:
        s += f" ({c['first']:,} under the pick, {c['second']:,} by the fallback)"
    if c.get("culture_locked"):
        s += f", {c['culture_locked']:,} of them kept though their culture could not build it"
    s += f"; <b>{c['refused']:,} named as not carried</b>"
    if c["refused"]:
        s += f" ({esc(c['why'])})"
    if c.get("not_placed_other"):
        s += (f"; {c['not_placed_other']:,} not placed for another reason (the carry's slot and district rules; the "
              "measure does not break it out per family)")
    s += ".</p>"
    if card["family"] == "hunting_grounds":
        s += ("<p class=cnt dim>Almost all of them land as the manor's hunting grounds: village hunter needs a culture "
              "parameter few cultures have (in Connacht all five became manor; the food note).</p>")
    return s


def card_html(i: int, c: dict) -> str:
    pick = next((x for x in c["candidates"] if x["key"] == c["pick"]), None)
    v17 = ", ".join(f"t{t}: {n:,}" for t, n in sorted(c["v17_tiers"].items()))
    head_badges = [f"<span class='badge conf-{esc(c['confidence'])}'>confidence: {esc(c['confidence_text'] or '-')}</span>"]
    if c["question"]:
        head_badges.append(f"<span class=badge>question {c['question']}</span>")
    if c["food_any"]:
        head_badges.append("<span class='badge foodb'>a candidate makes castle food</span>")
    if c["gate_unchecked_any"]:
        head_badges.append("<span class='badge nob'>a gate the tool cannot check</span>")
    if c["pictures_and_effects_disagree"]:
        head_badges.append("<span class='badge nob'>pictures and effects disagree</span>")
    if c["undefined"]:
        head_badges.append("<span class='badge nob'>a key not in 1.21.1</span>")
    if pick:
        prop = (f"<b>The proposal picks {esc(pick['name'])}</b> <code>{esc(pick['building'])}</code>"
                f" ({esc(c['confidence_text'])}). Why: {esc(c['reason'].split(':', 1)[-1].strip() or '-')}.")
    else:
        prop = f"<b>No pick: the proposal asks question {c['question']}.</b> {esc(c['question_text'])}"
    dis = ""
    if c["pictures_and_effects_disagree"]:
        dis = "<div class=diff><b>The pictures and the effects point different ways.</b> Both are quoted above.</div>"
    old_eff = ""
    if c["effects_tier1_1_20"]:
        old_eff = (f"<details><summary>1.20 effects at tier 1</summary><div class=eff>"
                   f"{esc('; '.join(c['effects_tier1_1_20']))}</div></details>")
    cands = "".join(cand_html(i, x, c) for x in c["candidates"])
    data = (f'data-family="{esc(c["family"])}" data-conf="{esc(c["confidence"])}" '
            f'data-food="{int(c["food_any"])}" data-gate="{int(c["gate_unchecked_any"])}"')
    return f"""<div class=card id="{esc(c['family'])}" {data}>
<div class=head><img src="{c['icon']}" alt=""><div class=grow>
<h3>{i + 1}. {esc(c['name'])} <code>{esc(c['family'])}</code> <span class=n>{c['seen']:,} in your campaign</span></h3>
<div>{' '.join(head_badges)}</div>
<div>In 1.20: {esc(c['did'] or '-')}</div>
<div class=dim>1.20 levels: {c['tiers_1_20']} tiers{('; your campaign (v17): ' + esc(v17)) if v17 else ''}.{'' if c['icon'] else ' No 1.20 picture: its file names none, and no picture of its key exists.'}</div>
{old_eff}</div></div>
<div class=prop>{prop}
<div><b>What the pictures say:</b> {esc(c['icons_evidence'] or '-')}</div>
<div><b>What the effects say:</b> {esc(c['effects_evidence'] or '-')}</div>{dis}</div>
{counts_html(c)}
{cands}
<label class=opt><input type=radio name="r{i}" value="__none"><div class=cand><b>None: name it as lost.</b> <span class=dim>No successor; the report names every one.</span></div></label>
<label class=opt><input type=radio name="r{i}" value="__later"><div class=cand><b>Ask me later.</b></div></label>
<textarea class=note placeholder="note (optional): a different building, a condition, anything"></textarea></div>"""


def resource_html(rs: list, questions: dict) -> str:
    rows = []
    for r in rs:
        alt = r["regular_alternative"]
        p = r["proposal"]
        high = [x for x in r["counterpart_levels"][:1] if x > 2]
        warn = (f" <span class=no>tier 1 needs district level {high[0]}, and R46 writes a resource district at level "
                f"1 or 2, so it could not stand there as written</span>" if high else "")
        mn = ""
        if r["r46_minor"]:
            mhigh = [x for x in r["r46_minor_levels"][:1] if x > 2]
            mn = (f"<div>R46's small building inside another resource district: {esc(r['r46_minor_name'])} "
                  f"<code>{esc(r['r46_minor'])}</code>, district level per tier {esc(lv(r['r46_minor_levels']))}"
                  + (f" <span class=no>(level {mhigh[0]} at tier 1)</span>" if mhigh else "") + ".</div>")
        alt_html = ""
        if alt:
            alt_html = (f"<div>The regular-district row question 11 offers: {esc(alt['name'])} <code>{esc(alt['building'])}</code> "
                        f"in the {esc(alt['district_name'])}; level 1: {esc(alt['plain'])}. "
                        f"{food_html(alt)}</div>")
        if r["r46_carries"]:
            dist = (f"R46 carries it into the {esc(r['district_name'])} <code>{esc(r['district'])}</code> "
                    f"({r['district_levels']} levels), only where the county has the good, at the old tier but at most "
                    f"level 2")
        else:
            where = (f"the {esc(r['district_name'])} <code>{esc(r['district'])}</code>" if r["district"]
                     else "a small building shared by several resource districts")
            dist = (f"The proposal puts it with the resource districts ({where}). <span class=no>But R46 carries only "
                    f"quarries, logging camps, orchards and elephant pens today, so nothing carries this family.</span> "
                    f"None in your campaign")
        rows.append(f"""<div class="card small"><div class=head><img src="{r['icon']}" alt=""><div class=grow>
<h3>{esc(r['name'])} <code>{esc(r['family'])}</code> <span class=n>{r['seen']:,} in your campaign</span></h3>
<div>In 1.20: {esc(r['did'] or '-')}</div>
<div>{dist}. The proposal: {esc(p.get('lost', '') or '-')} ({esc(p.get('confidence', '-'))}).</div>
<div class=row><img class=sm src="{r['counterpart_icon']}" alt=""><div>The 1.21 building with its picture or key:
{esc(r['counterpart_name'])} <code>{esc(r['counterpart'])}</code>, in {esc(', '.join(x.replace('_district', '') for x in r['counterpart_hosts']) or '-')};
district level per tier {esc(lv(r['counterpart_levels']))}{warn}. Level 1: {esc(r['counterpart_plain'])}.</div></div>
{mn}{alt_html}</div></div></div>""")
    q = esc(questions.get(11, ""))
    return f"""<h2 id=resource>The ten resource-district families</h2>
<p>Their 1.21 counterparts live in resource districts, which follow the county's goods, so the proposal leaves them to R46 rather than this table.
R46 itself carries four of them today: quarries, logging camps, orchards and elephant pens. The other six are carried by nothing, and none is in your campaign.
The proposal asks one question about all ten together (question 11): {q}</p>
<div class="card group" id="__group_resource" data-family="__group_resource">
<label class=opt><input type=radio name="g_resource" value="r46_after"><div class=cand><b>R46 only, after the game's conversion</b> (as today).</div></label>
<label class=opt><input type=radio name="g_resource" value="r46_before_too"><div class=cand><b>Also through R46 before the conversion</b> (phase one).</div></label>
<label class=opt><input type=radio name="g_resource" value="regular_row_too"><div class=cand><b>Also give them a regular-district row</b> (elephant pens to elephantry barracks, quarries to guild builders, logging camps to communal woodland).</div></label>
<label class=opt><input type=radio name="g_resource" value="__later"><div class=cand><b>Ask me later.</b></div></label>
<textarea class=note placeholder="note (optional)"></textarea></div>
{''.join(rows)}"""


def other_html(os_: list, questions: dict) -> str:
    rows = []
    for o in os_:
        ok = ("defined in 1.21.1: " + esc(", ".join(o["keys_1_21_1"])) + " in "
              + esc(", ".join(o["districts_1_21_1"]) or "-")) if o["defined_1_21_1"] else "<span class=no>not defined in 1.21.1</span>"
        if o["wonder_lookup_finds"] is False:
            ok += ". <span class=no>The wonder lookup does not find its district today (H5), so it is not carried yet</span>"
        rows.append(f"""<div class="card small"><div class=head><img src="{o['icon']}" alt=""><div class=grow>
<h3>{esc(o['name'])} <code>{esc(o['family'])}</code> <span class=n>{o['seen']:,} in your campaign</span></h3>
<div>Carried by {esc(o['rule'])}: {esc(o['line'])}. <span class=dim>{ok}.</span></div></div></div></div>""")
    q = esc(questions.get(12, ""))
    return f"""<h2 id=other>The ten carried by other rules</h2>
<p>Wonders and duchy-capital buildings keep their key in their own districts, so other rules carry them, not this table.
The proposal asks one question about them (question 12): {q}</p>
<div class="card group" id="__group_other" data-family="__group_other">
<label class=opt><input type=radio name="g_other" value="yes"><div class=cand><b>Yes:</b> name the rule in each row's open text, and stop listing duchy-capital families as lost.</div></label>
<label class=opt><input type=radio name="g_other" value="no"><div class=cand><b>No:</b> leave the rows and the report as they are.</div></label>
<label class=opt><input type=radio name="g_other" value="__later"><div class=cand><b>Ask me later.</b></div></label>
<textarea class=note placeholder="note (optional)"></textarea></div>
{''.join(rows)}"""


JS = r"""
const K = PAGE_KEY;
const cards = [...document.querySelectorAll('.card[data-family]')];
const answerable = cards.filter(c => !c.dataset.family.startsWith('__'));
function read(c) {
  const r = c.querySelector('input[type=radio]:checked');
  const n = c.querySelector('.note');
  const v = r ? r.value : null;
  const o = {family: c.dataset.family, choice: v, note: n && n.value ? n.value : ''};
  if (v && v.includes('@')) { const [b, d] = v.split('@'); o.building = b; o.district = d; }
  return o;
}
function save() {
  const all = {};
  cards.forEach(c => { const o = read(c); if (o.choice || o.note) all[c.dataset.family] = o;
    c.classList.toggle('done', !!o.choice && o.choice !== '__later');
    c.classList.toggle('later', o.choice === '__later'); });
  localStorage.setItem(K, JSON.stringify(all));
  const done = answerable.filter(c => { const o = all[c.dataset.family]; return o && o.choice && o.choice !== '__later'; }).length;
  const later = answerable.filter(c => { const o = all[c.dataset.family]; return o && o.choice === '__later'; }).length;
  document.getElementById('count').textContent = done + ' of ' + answerable.length + ' cards answered' + (later ? ', ' + later + ' marked "ask me later"' : '');
  filter();
  return all;
}
function load() {
  let st = {};
  try { st = JSON.parse(localStorage.getItem(K) || '{}'); } catch (e) { st = {}; }
  cards.forEach(c => { const v = st[c.dataset.family]; if (!v) return;
    if (v.choice) { const r = [...c.querySelectorAll('input[type=radio]')].find(x => x.value === v.choice); if (r) r.checked = true; }
    const n = c.querySelector('.note'); if (n && v.note) n.value = v.note; });
}
function filter() {
  const f = id => document.getElementById(id).checked;
  const confs = ['high', 'medium', 'low'].filter(x => f('f_' + x));
  answerable.forEach(c => {
    let show = true;
    if (f('f_unanswered') && c.classList.contains('done')) show = false;
    if (['high', 'medium', 'low'].includes(c.dataset.conf) && !confs.includes(c.dataset.conf)) show = false;
    if (f('f_food') && c.dataset.food !== '1') show = false;
    if (f('f_gate') && c.dataset.gate !== '1') show = false;
    c.style.display = show ? '' : 'none';
  });
}
function download() {
  const all = save();
  const out = {page: K, saved: new Date().toISOString(), answers: Object.values(all)};
  const a = document.createElement('a');
  a.href = URL.createObjectURL(new Blob([JSON.stringify(out, null, 1)], {type: 'application/json'}));
  a.download = K + '-answers.json';
  document.body.appendChild(a); a.click(); a.remove();
}
load();
cards.forEach(c => { c.addEventListener('change', save); c.querySelectorAll('textarea').forEach(t => t.addEventListener('input', save)); });
document.querySelectorAll('#bar input[type=checkbox]').forEach(x => x.addEventListener('change', filter));
save();
"""

CSS = """
body{font:14px system-ui,sans-serif;max-width:1180px;margin:0 auto 40px;padding:0 14px;background:#f3f3f3;color:#222}
h1{margin:16px 0 6px} h2{margin:28px 0 6px} h3{margin:0 0 4px;font-size:16px}
code{font-size:12px;color:#555;background:#eef;padding:0 3px;border-radius:3px}
.card{background:#fff;border-radius:8px;padding:12px 14px;margin:14px 0;box-shadow:0 1px 3px #0002}
.card.small{padding:8px 12px;margin:8px 0} .card.group{border-left:4px solid #68a}
.card.done{outline:2px solid #4a8} .card.later{outline:2px dashed #c90}
.head{display:flex;gap:14px;align-items:flex-start} .grow{flex:1} .row{display:flex;gap:10px;align-items:flex-start;margin-top:4px}
img{width:64px;height:64px;border:1px solid #ddd;flex:none;background:#fff} img.sm{width:40px;height:40px}
img[src=""]{visibility:hidden}
.n{font-weight:normal;color:#666;font-size:13px} .dim{color:#777;font-size:12px}
.badge{display:inline-block;font-size:11px;padding:1px 6px;border-radius:9px;background:#eee;margin:2px 4px 2px 0}
.conf-high{background:#d8f0dc} .conf-medium{background:#f5eccc} .conf-low{background:#f6d9d4}
.foodb{background:#e3ecfa} .nob{background:#fbe1e1}
.prop{font-size:13px;background:#f7f7fa;padding:8px;border-radius:5px;margin:8px 0} .prop div{margin-top:4px}
.cnt{font-size:13px;margin:6px 0}
.opt{display:flex;gap:10px;align-items:flex-start;padding:8px;margin:8px 0;border:1px solid #e4e4e4;border-radius:6px;cursor:pointer}
.opt:hover{background:#fafafa} .opt.pick{border-color:#4a8;background:#f3fbf6}
.cand{flex:1;font-size:13px} .cand>div{margin-top:3px} .role{font-size:11px;color:#376;font-style:italic;margin-left:6px}
ul.gates{margin:2px 0 0 0;padding-left:18px} ul.gates li{margin:1px 0}
.ok{color:#276b3a} .no{color:#a33} .food{color:#2a4f8a}
.diff{background:#fff6e0;border-left:3px solid #e0a000;padding:4px 8px;margin-top:6px;font-size:12px} .diff ul{margin:2px 0;padding-left:18px}
.eff{font-size:12px;color:#444;margin:4px 0}
details summary{cursor:pointer;color:#468;font-size:12px}
.note{width:96%;min-height:34px;margin-top:6px;font:13px system-ui}
#bar{position:sticky;top:0;background:#222;color:#fff;padding:8px 12px;border-radius:0 0 6px 6px;z-index:9;font-size:13px}
#bar button{margin-right:12px;font-weight:bold} #bar label{margin-right:10px;white-space:nowrap}
.toc{font-size:12px;line-height:1.9} .key dt{font-weight:bold;margin-top:6px} .key dd{margin-left:16px}
"""


def render(data: dict) -> str:
    cards = data["cards"]
    body = "".join(card_html(i, c) for i, c in enumerate(cards))
    toc = " &middot; ".join(f'<a href="#{esc(c["family"])}">{esc(c["name"])}</a> {c["seen"]:,}' for c in cards)
    n_diff = sum(1 for c in cards for x in c["candidates"] if x["differs"])
    n_cands = sum(len(c["candidates"]) for c in cards)
    js = JS.replace("PAGE_KEY", json.dumps(data["page"]))
    return f"""<!DOCTYPE html><html lang=en><head><meta charset=utf-8>
<title>Successor review v5: what each open 1.20 building becomes in 1.21.1</title><style>{CSS}</style></head><body>
<div id=bar><button onclick="download()">Download my answers</button><span id=count></span><br>
Show: <label><input type=checkbox id=f_unanswered> unanswered only</label>
<label><input type=checkbox id=f_high checked> high</label><label><input type=checkbox id=f_medium checked> medium</label>
<label><input type=checkbox id=f_low checked> low confidence</label>
<label><input type=checkbox id=f_food> a candidate makes castle food</label>
<label><input type=checkbox id=f_gate> has a gate the tool cannot check</label></div>
<h1>Successor review v5: what each open 1.20 building becomes in 1.21.1</h1>
<p><b>How to use it.</b> Each card is one 1.20 building the update cannot carry yet; pick the 1.21 building it should become, or "none", or "ask me later".<br>
Your answers stay in this browser as you go, so a reload keeps them.<br>
When you are done, press <b>Download my answers</b>: it saves a file that becomes rows of the successor table.</p>
<p>{len(cards)} cards, largest first by how many your campaign holds (the table's <code>seen</code>, counted in v17, the founding campaign's 1.20 save). Then the ten resource-district families and the ten carried by other rules, each under its own heading.
Under each card: the old building and what it did; the proposal's pick and its reason; what the pictures and the effects say; how many would be carried; then each candidate as the installed game 1.21.1 defines it.
The proposal's pick is green.</p>
<p><b>New since v4.</b> The game is now 1.21.1, and every candidate is read from its files: {n_diff} of {n_cands} candidates differ from what the proposal read on 1.21.0 (each says how, in a yellow box).
Each candidate lists what gates it, and whether the tool can check that gate today.
Each candidate says whether it makes a castle's food: cereals (grain, millet, rice) or meat (fish counts as meat). A grown settlement needs both, and only food makes it fed.</p>
<p class=dim>Gate words: <b>culture</b> a cultural parameter; <b>coast or river</b>; <b>neighbouring realm</b> a county beside another top liege's (the border forts); <b>government</b> a government flag (tribal, wanua, mandala); <b>innovation</b>; <b>rite or faith</b>; <b>market owner</b>; <b>production in the market</b>.
"The tool checks this" means the update evaluates it from the save and the map; "cannot check this yet" means a building behind it is refused, and the update falls to the next candidate.</p>
<div class=toc>{toc} &middot; <a href="#resource">resource families</a> &middot; <a href="#other">carried by other rules</a></div>
{body}
{resource_html(data['resource'], data['questions'])}
{other_html(data['other'], data['questions'])}
<h2>Key</h2><dl class="key">
<dt>v17</dt><dd>the founding campaign's 1.20 save; the table's <code>seen</code> counts its buildings.</dd>
<dt>route golden</dt><dd>the update output of the 1.8.1 founding save, on which the asset-carry set measured the proposal's rows (_todo/ASSET-CARRY-SET.md).</dd>
<dt>the proposal</dt><dd>2026-11-25__22-51-12__claude_proposed-successors-for-the-61-open-building-families.md; its questions 1 to 12 and decisions 1 to 4 are in its sections 1 and 3.</dd>
<dt>decision 1</dt><dd>the picture-and-key rule: a 1.21 building that keeps the old key or reuses the old picture, stands on the family's holding and does the same job is the successor.</dd>
<dt>decision 2 (2a, 2b, 2c)</dt><dd>how far the carry's checks reach: (a) fall to the next candidate on a refusal, (b) give the carry the fuller facts (government, innovations), (c) a district whose prerequisite district is missing. All three were built after the proposal (0.6.179); the gate lines on each card show the tool as it is now.</dd>
<dt>decision 3</dt><dd>the tier ceiling: raise a district past the holding's own tier, or cap it. The carry raises today.</dd>
<dt>decision 4</dt><dd>districts as successors: the carry writes no district without a kept building, so "a district alone" cannot be written yet.</dd>
<dt>H1</dt><dd>a successor in a holding's own district (castle garrison, megalith) would be written into a regular slot; the proposal's section 1.</dd>
<dt>H2</dt><dd>two families mapped to the same 1.21 building in one holding would write it twice; the proposal checked that the pairs it proposes cannot meet in one holding.</dd>
<dt>CLIP</dt><dd>a picture-similarity score from 0 to 1, from the 2026-11-19 icon work (1.0 means the same picture).</dd>
<dt>(rev)</dt><dd>the proposal's own reverse search of which 1.21 buildings reuse an old picture, for families the 11-19 icon probe did not cover.</dd>
<dt>review pick, the v3 review</dt><dd>the suggestion of the 2026-11-19 review page, v3 (2026-11-19__21-47-24__s1-review-v3.html).</dd>
<dt>the S1 list, Group B, Group C</dt><dd>the 2026-11-19 successor list and its groups (B: a successor only in a gated district; C: the lead's picks from the 1.21 menu); notes/testing/2026-11-19__13-25-00__measure__s1-successor-table.md.</dd>
<dt>R41/R42</dt><dd>the update's rules that carry regular districts, before and after the game's conversion; "today" in the proposal means the facts they passed on 2026-11-25.</dd>
<dt>H5</dt><dd>the wonder lookup misses temple_in_jerusalem_01, which 1.21 keeps in the Dome of the Rock district.</dd>
<dt>R33/R35, R45/R48, R46</dt><dd>the update's rules that carry wonders, duchy-capital districts and resource districts (docs/rules.md).</dd>
<dt>G1</dt><dd>the border-forts gate (a county beside another top liege's), evaluated since 0.6.184.</dd>
<dt>grow</dt><dd>the default for lost buildings: every carried district is written and the settlement's size raised to hold them.</dd>
<dt>wanua, mandala, contado</dt><dd>1.21 governments and a cultural parameter that gate those districts and buildings.</dd>
</dl>
<p class=dim>Built {esc(data['stamp'])} by tests/one-offs/thinking/successor_review_v5.py from the installed game ({esc(data['game'])}), the successor table, the proposal and the asset-carry set. The data is in the .json beside this page.</p>
<script>{js}</script></body></html>"""


def main(argv: list[str]) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--out-dir", default=str(ROOT / "private/claude/review"))
    ap.add_argument("--stamp", default=_dt.datetime.now().strftime("%Y-%m-%d__%H-%M-%S"))
    ap.add_argument("--game", default=str(GAME))
    a = ap.parse_args(argv)
    data = build(Path(a.game), a.stamp)
    out = Path(a.out_dir)
    page = out / f"{a.stamp}__successor-review-v5.html"
    js = out / f"{a.stamp}__successor-review-v5.json"
    page.write_text(render(data), encoding="utf-8")
    js.write_text(json.dumps(strip_icons(data), indent=1, ensure_ascii=False, default=list), encoding="utf-8")
    cards = data["cards"]
    n_c = sum(len(c["candidates"]) for c in cards)
    n_d = sum(1 for c in cards for x in c["candidates"] if x["differs"])
    undefined = [k for c in cards for k in c["undefined"]]
    print(f"wrote {page} ({page.stat().st_size:,} bytes) and {js.name}")
    print(f"{len(cards)} cards, {n_c} candidates ({n_d} differ from the proposal's 1.21.0 reading); "
          f"{len(data['resource'])} resource, {len(data['other'])} other; undefined: {undefined or 'none'}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
