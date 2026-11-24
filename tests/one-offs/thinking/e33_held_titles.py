"""E33 (2026-11-24): the titles our 1.20 output holds that 1.21 does not define (174; 15 held). For each held one:
its holder (the land check's name for them), whether the holder is in the player's realm, the holder's primary title,
the dead-title rule's class and successors for it (1.20.1.2's map as old, 1.21's as new), and what that person holds
after the game's 1.21 conversion (the game's re-save).

Run: python -I tests/one-offs/thinking/e33_held_titles.py <our 1.20 output> <the game's re-save of it> "<1.20 game folder>" "<1.21 game folder>"
Read-only.
"""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT))
from ck3_save_migrator import deadtitles as D  # noqa: E402
from ck3_save_migrator import lint as L  # noqa: E402
from ck3_save_migrator import translate as TR  # noqa: E402
from ck3_save_migrator.land import Land  # noqa: E402
from ck3_save_migrator.savefile import read_save  # noqa: E402
from ck3_save_migrator.transplant import TITLES, TitleView  # noqa: E402


def game(p: str) -> Path:
    return Path(p) / "game" if (Path(p) / "game").is_dir() else Path(p)


def main(out_p: str, resave_p: str, old_game: str, new_game: str) -> None:
    g, r = read_save(out_p).gamestate, read_save(resave_p).gamestate
    defined, conv = L.defined_title_keys(game(new_game))
    maps = {m.key: m for m in D.classify(g, game(old_game) / "common" / "landed_titles",
                                         game(new_game) / "common" / "landed_titles", set(conv))}
    keys = {k.decode(): i for k, i in TR.keyed(g, TITLES).items()}
    view = TitleView(g, dict(TR.entries(g, TITLES)))
    lo, lr = Land(g), Land(r)
    realm = lo.realm()
    rkeys = {i: k.decode() for k, i in TR.keyed(r, TITLES).items()}
    rview = TitleView(r, dict(TR.entries(r, TITLES)))
    after: dict[int, list[str]] = {}
    for i in rview.ids():
        h = rview.holder(i)
        if h is not None:
            after.setdefault(h, []).append(rkeys.get(i, "?"))
    gone = [k for k in keys if not k.startswith("x_") and k not in defined]
    held = [(k, view.holder(keys[k])) for k in gone if view.holder(keys[k]) is not None]
    print(f"titles 1.21 does not define: {len(gone)}; held: {len(held)}; the player: {lo.who(lo.player)}")
    for k, h in held:
        m = maps.get(k)
        cls = f"{m.kind}/{m.cls} -> {', '.join(m.successors[:3]) or '-'}" if m else "not classified"
        mine = sorted(t for t in after.get(h, []) if not t.startswith("x_"))
        hb = str(h).encode()                        # the land check keys characters by bytes
        print(f"- {k}: held by {lo.who(hb)} ({'in the realm' if hb in realm else 'outside the realm'}); "
              f"R15: {cls}; after the conversion holds {len(mine)}: {', '.join(mine[:6])}")


if __name__ == "__main__":
    main(*sys.argv[1:5])
