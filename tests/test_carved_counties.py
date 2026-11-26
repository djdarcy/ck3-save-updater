"""E33 kind (b), the 1.21 step's carved counties (the we-create design, addenda J to R, P to P.7; 2026-11-25): the
pieces R50 writes after the transplant's edit pass, and the lint line that predicts the game's loss at load.

- A carved county starts from the record of the county its land came from (development, its progress, control,
  culture, faith), not the empty record the game would create (prosperity 0, control 25: GAME-BUGS #20).
- It is dated the save's date, with a last history line naming its holder (the director's compare: the carried entry
  kept the reference's date and stopped its history there).
- A county whose capital barony someone other than the count holds is named by lint (a new game has none; the game
  takes the barony for the count at its load)."""

from __future__ import annotations

from pathlib import Path

from ck3_save_migrator import lint as L
from ck3_save_migrator import translate as T
from ck3_save_migrator.rules import to_1_21 as R
from tests.test_translate import gamestate, title

COUNTIES = ("county_manager={\n\tcounties={\n"
            "\t\tc_parent={\n\t\t\tdevelopment=9\n\t\t\tdevelopment_progress=75.19\n"
            "\t\t\tmodifier=\"timed_one\"\n\t\t\tcounty_control=100\n\t\t\tculture=56\n\t\t\trite=152\n\t\t}\n"
            "\t\tc_kept={\n\t\t\tdevelopment=3\n\t\t}\n"
            "c_col0={\n\tdevelopment=5\n\tcounty_control=46\n}\n\t}\n}\n")     # as the carry writes it: column 0
META = "meta_data={\n\tversion=\"1.20.1.2\"\n\tmeta_date=987.10.27\n}\n"


def save(titles: str = "") -> bytes:
    return META.encode() + gamestate(titles=titles, extra=COUNTIES)


def county(g: bytes, key: str) -> str:
    import re
    m = re.search(r"\n\t\t" + key + r"=\{([^}]*)\}", g.decode())
    return m.group(1) if m else ""


def test_a_carved_county_starts_from_its_parents_record_not_an_empty_one():
    rows = [{"successors": ["c_new"], "parent": "c_parent"}, {"successors": ["c_kept"], "parent": "c_parent"},
            {"successors": ["c_col0"], "parent": "c_parent"}, {"successors": ["c_orphan"], "parent": None}]
    g = R.carved_county_records(save(), rows)
    new = county(g, "c_new")
    for field in ("development=9", "development_progress=75.19", "county_control=100", "culture=56", "rite=152"):
        assert field in new, field
    assert "timed_one" not in new                     # the parent's timed modifiers stay its own
    # a record the carry already brought (the reference's) is replaced, never left beside the new one: one each
    text = g.decode()
    for key in ("c_kept", "c_col0", "c_new", "c_parent"):
        assert text.count(f"{key}={{") == 1, key
    assert "development=9" in county(g, "c_kept") and "development=9" in county(g, "c_col0")
    assert "county_control=46" not in text
    assert "c_orphan" not in text                      # no parent known: nothing invented


def test_a_carved_county_is_dated_today_and_its_history_ends_with_its_holder():
    g = save(title(1, "c_new", "\tholder=40\n\tdate=963.1.1\n\thistory={ 860.1.2=6480 }\n")
             + title(2, "c_bare", "\tholder=41\n\tdate=970.1.1\n")
             + title(3, "c_other", "\tholder=42\n\tdate=950.1.1\n"))
    out = R.carved_title_dates(g, [{"successors": ["c_new"]}, {"successors": ["c_bare"]}])
    ent = {T._depth0(out, e, T._KEY).decode(): out[e.open:e.close].decode()
           for _, e in T.entries(out, "landed_titles/landed_titles")}
    assert "date=987.10.27" in ent["c_new"] and "860.1.2=6480" in ent["c_new"] and "987.10.27=40" in ent["c_new"]
    assert "date=987.10.27" in ent["c_bare"] and "history={ 987.10.27=41 }" in ent["c_bare"]
    assert "date=950.1.1" in ent["c_other"] and "history" not in ent["c_other"]     # not carved: untouched


class _View:
    """What carved_counties reads of the save's titles: ids, holders, de jure lieges."""
    def __init__(self, rows):                       # save id -> (key, holder, de jure save id)
        self.rows = rows

    def ids(self):
        return list(self.rows)

    def holder(self, i):
        return self.rows[i][1]

    def de_jure(self, i):
        return self.rows[i][2]


class _T:
    def __init__(self, ref_keys, save_rows):
        self.ref, self.view = ref_keys, _View(save_rows)

    def title_keys(self):
        return self.ref

    def save_titles(self):
        return self.view

    def save_title_key(self, i):
        return self.view.rows[i][0] if i in self.view.rows else ""


def _map(tmp_path: Path, text: str) -> Path:
    lt = tmp_path / "game" / "common" / "landed_titles"
    lt.mkdir(parents=True)
    (lt / "00.txt").write_text(text)
    return tmp_path / "game"


MAP = ("c_old = { b_old = { province = 1 } b_mid = { province = 2 } b_low = { province = 3 } }\n"
       "c_new = { b_cap = { province = 4 } b_two = { province = 5 } }\n"
       "c_far = { b_far = { province = 6 } }\n")


def test_carved_counties_names_who_holds_each_and_where_its_record_comes_from(tmp_path: Path):
    """The capital's campaign holder is the count; with the capital unheld, the holder of the county it came from;
    with the capital new land, the county a held barony came from; a county with no campaign holding, and one kind (a)
    already gives, get no row."""
    import pytest
    game = _map(tmp_path, MAP + "c_three = { b_new = { province = 7 } b_kept = { province = 8 } }\n"
                "c_four = { b_x = { province = 9 } }\n")
    ref = {100: "c_new", 101: "c_far", 102: "c_three", 103: "c_four"}
    # c_new: capital b_cap held by 41, a baron of c_old (held by 40)
    save = {1: ("c_old", 40, None), 2: ("b_cap", 41, 1), 3: ("b_two", None, 1),
            # c_three: capital new land (absent); b_kept held by 42 sits in c_old
            4: ("b_kept", 42, 1),
            # c_far: no campaign holding at all
            5: ("b_far", None, 1)}
    rows, carved = R.carved_counties(_T(ref, save), game, set())
    got = {r["successors"][0]: (r["holder"], r["parent"]) for r in rows}
    assert got == {"c_new": (41, "c_old"), "c_three": (40, "c_old")}
    assert carved == {100: 41, 102: 40}
    rows, _ = R.carved_counties(_T(ref, save), game, {"c_new"})        # kind (a) already gives c_new
    assert {r["successors"][0] for r in rows} == {"c_three"}
    # an unheld capital: the county the CAPITAL sat in decides, not the held barony's (c_bogen, 2026-11-25): b_cap
    # unheld in c_old (40); b_two held by 43 in another county, c_side, held by 44
    save2 = {**save, 2: ("b_cap", None, 1), 3: ("b_two", 43, 7), 7: ("c_side", 44, None)}
    rows, _ = R.carved_counties(_T(ref, save2), game, set())
    assert {r["successors"][0]: r["holder"] for r in rows}["c_new"] == 40
    # the old county's count holding more of the new county than the capital's holder: refused, by name
    save3 = {**save, 3: ("b_two", 40, 1), 6: ("b_x", 40, 1)}
    game3 = _map(tmp_path / "g3", "c_old = { b_old = { province = 1 } }\n"
                 "c_new = { b_cap = { province = 4 } b_two = { province = 5 } b_x = { province = 9 } }\n")
    with pytest.raises(ValueError, match="old county's count 40 holds more of it"):
        R.carved_counties(_T({100: "c_new"}, save3), game3, set())


def test_lint_finds_a_county_record_written_twice():
    """No game-written save has a county key twice in county_manager/counties (the carry's column-0 record beside
    the carved step's two-tab one was the case)."""
    twice = save().replace(b"\t\tc_kept={", b"c_parent={\n\tdevelopment=5\n}\n\t\tc_kept={", 1)
    rep = L.LintReport()
    L.check_county_records_unique(twice, rep)
    f = next(x for x in rep.findings if x.check == "county record written twice")
    assert f.count == 1 and "c_parent: 2 records" in f.examples[0] and f.severity == "error"
    rep = L.LintReport()
    L.check_county_records_unique(save(), rep)
    assert not rep.findings


def test_lint_names_a_capital_barony_held_by_someone_other_than_the_count(tmp_path: Path):
    lt = tmp_path / "common" / "landed_titles"
    lt.mkdir(parents=True)
    (lt / "00.txt").write_text("c_a = { b_a1 = { province = 1 } b_a2 = { province = 2 } }\n"
                               "c_b = { b_b1 = { province = 3 } }\n")
    g = gamestate(titles=title(0, "c_a", "\tholder=40\n") + title(1, "b_a1", "\tholder=41\n")
                  + title(2, "b_a2", "\tholder=40\n") + title(3, "c_b", "\tholder=50\n")
                  + title(4, "b_b1", "\tholder=50\n"))
    rep = L.LintReport()
    L.check_capital_holders(g, rep, tmp_path)
    f = next(x for x in rep.findings if x.check.startswith("capital barony"))
    assert f.count == 1 and f.severity == "warn" and "c_a" in f.examples[0] and "b_a1" in f.examples[0]
    # E47: the save's own capital flag wins over file order. Flagged b_a2 (the count's), c_a is fine, although b_a1 (the
    # file's first) is someone else's; flagged b_a1, the warning stands
    flagged = gamestate(titles=title(0, "c_a", "\tholder=40\n") + title(1, "b_a1", "\tholder=41\n\tde_jure_liege=0\n")
                        + title(2, "b_a2", "\tholder=40\n\tde_jure_liege=0\n\tcapital_barony=yes\n")
                        + title(3, "c_b", "\tholder=50\n") + title(4, "b_b1", "\tholder=50\n"))
    rep = L.LintReport()
    L.check_capital_holders(flagged, rep, tmp_path)
    assert not [x for x in rep.findings if x.check.startswith("capital barony")]
    rep = L.LintReport()
    L.check_capital_holders(flagged.replace(b"\tcapital_barony=yes\n", b"").replace(
        b"\tholder=41\n\tde_jure_liege=0\n", b"\tholder=41\n\tde_jure_liege=0\n\tcapital_barony=yes\n"), rep, tmp_path)
    assert next(x for x in rep.findings if x.check.startswith("capital barony")).count == 1
