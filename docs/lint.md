# Checking a save before you load it

`lint` reads a save and reports, without changing it:

- **errors**: broken links the game reads by number, such as a faith or rite that points nowhere or a character without a rite;
- **warnings**: links that point at nothing but that the update does not write, which old saves often carry already;
- **what the game will log**: each kind of complaint the current game writes to its error log when it reads this save, with a predicted count and examples;
- **unknown names**: setting names neither the game nor the mods know.

`migrate` runs the same checks on every output by default, prints them, and writes them next to the output as `<name>.lint.json` (`--no-lint` skips them). The predictions depend on which mods will be active: by default the checks assume the Workshop mods the save itself lists (those installed); `--mods none` on `lint`, or `--lint-mods none` on `migrate`, predicts a load with no mods. Pointing the checks at the game folder (found automatically, or `--game-dir`) and a save from the current version (`--reference`) makes them more complete.

```bash
ck3update lint "My_Old_Campaign.migrated.ck3" --json "My_Old_Campaign.lint.json"
```

## Options

| Option | What it does |
|---|---|
| `--reference` | a save written by the target game version, for the key-name check and the portrait data length; `none` to skip |
| `--game-dir` | the game's `game` folder (default: `$CK3_GAME_DIR` or the usual Steam paths) |
| `--target` | the game version the save will be loaded into, such as `1.21`. The default is the installed game's version, and the save's own when that can't be read |
| `--no-keys` | skip the checks that need game data: key names and what the game will log (the installed game, whichever version it is) |
| `--mods save` / `--mods none` | assume the save's own Workshop mods are active (the default, those installed), or none |
| `--check NAME` | run only this check. Repeat it, or give several names with commas. Every check left out is listed as skipped, so a short report is never mistaken for a clean one |
| `--list-checks` | list the names `--check` takes, and stop |
| `--before` | the save this one was loaded from: use it when the game has re-saved an update's output. It also runs the land check: titles your realm held there that are held outside your realm here, titles that no longer exist, and people in your realm left with no land ([the land check](reports.md)). Report only: the exit code is unchanged |
| `--json` | write the findings to this JSON file. Each finding lists every item under `items`, not only the examples the screen shows, so a count can be checked against its list |

A check that cannot run, because there is no game folder or reference save to compare against, is listed as skipped rather than passed.

Lint checks a save against the game it will be loaded into, called the target game. That is the version given with `--target`. Without it, lint takes the installed game's version. If the installed game's version can't be read, it takes the save's own. Lint's first lines say which target it used and which reference save it compared with.

A save can be older than the target game. An update for 1.21 writes a save stamped 1.20 on purpose, and the game converts it when it first loads it. Lint says so in one line and checks the save against 1.21. The check of carried fields is the exception. It follows the save's own version, because the game reads the file in that format before it converts it.

The reference save should be from the target game's version. If one was found by default and it is from another version, lint sets it aside, says so, and says what it used instead. Comparing with the wrong version reports differences that are only the version's. A reference you name with `--reference` is always used, with a warning if its version differs from the target. A copy installed from PyPI has no default reference. It uses one only when you name it or set `CK3_REFERENCE_SAVE`.

## The checks

Each finding is described in plain words first. For what the game will log, the game's own log wording is the check's name, so it can be found in the game's error log.

### Errors

- braces balance;
- entry ids are unique in each id space, and so are their slots (two objects of the same kind sharing a number, which the game cannot load);
- title keys are unique;
- title lieges point at titles that exist;
- a barony's de facto liege is its de jure county;
- capital baronies have a county;
- held counties have a county record (without it a county has no culture, faith or development, and scripts that ask for them fail);
- vassal contracts name both parties;
- a claim is written on both sides: on the claimant (`claim={ { title=... } }`) and in the title's list of claimants. A save the game writes keeps the two in step. A claim on one side only was left half written, and is a warning;
- every character has a rite, and character rite ids exist;
- characters with a rite have a rites database (people copied in without the religion rules);
- title names only inside `title_name_data` (also a title with inline names and no `title_name_data`, the older layout R3 moves);
- every county has an existing rite;
- rites point at faiths, characters and rites that exist;
- faiths point at religions, rites, organizations, holy sites and titles that exist;
- religions, holy sites, organizations and holy orders point at faiths, rites and titles that exist;
- script variables point at faiths and religions that exist;
- a ruler's primary title is their highest title;
- title liege chains end (no title is its own liege, directly or through others);
- vassal contracts bind living characters;
- a vassal ruler has a contract with their liege;
- nothing lives on a province the new map made impassable;
- `meta_data` entries all have a key;
- a title made while the game runs is registered in `dynamic_templates`;
- a mercenary company's title exists, and names the company back;
- army links resolve both ways;
- AI war coordinators have been run, and AI war plans and strategies point at things that exist;
- the titles a fresh game has exist in the save: a title the fresh game of the target version has, unheld, that the save lacks and that one of the game's scripts names. Each is listed with the files that name it, since a script that names a missing title fails when it runs. "The game's scripts" means `common/` (outside `landed_titles`, which defines the titles) and `events/`. The localization is not read, because it names every title, and `gui/` and `gfx/` are not read. Without the game folder the scripts cannot be read, and every unheld title the save lacks is counted here.

### Warnings

- held baronies have a county (the game logs only capital baronies, but every orphan is land no county holds);
- template cultures are registered on the game's list of cultures made from its definitions;
- character culture ids exist;
- character house ids exist;
- family links (spouses, children, real fathers) point at characters in the save;
- title holders are characters in the save;
- `title_name_data` follows `coat_of_arms_id` (a placement detail; the game logged nothing for it);
- county culture ids exist;
- a courtier's employer is alive;
- a baron has a contract with their county's holder;
- a ruler's domain lists only titles they hold;
- stored script scopes point at things that exist;
- armies have soldiers;
- a mercenary company's title key is `x_mc_<company id>` (a candidate check: a title keyed for another company; no rule fixes it yet);
- entries carry the fields the game's own entries of that kind carry. Each line names a kind of entry (faiths, titles, artifacts...), the field, how many lack it or leave it empty, and a few examples. Where the cost is known it says so: a faith with no faith type shows a blank wherever an event names its god. The comparison is with the reference save when one is given, otherwise with the record of fields shipped for the save's game version (1.20.1.2 and 1.21.0 today). A field the game itself leaves out of some entries is reported only when more of the save's entries lack it than the game's own share allows. With no record for the version and no reference save, the check is skipped and says so. It takes about a minute on a large save.

  Some fields stay unfilled because nothing settles them. The update writes a value only when the game fills it in on load, when the entry's other fields decide it in every one of the game's own saves, or when it is the game's own "nothing". An artifact's type, wealth, quality and modifiers follow from nothing else, so they stay a warning, and the line says which measurement found no rule. So does the template of a culture made in play. Lint does not guess them.

### Information

- titles a fresh game has that the save lacks, but that the game creates by itself. These are measured per game version on the game's own saves of updated campaigns: for 1.21, the 290 titles its conversion creates (its new counties and their baronies);
- titles a fresh game has unheld that no game script names: counted, since nothing fails without them;
- titles a fresh game has held that the save lacks: a ruler of the fresh game holds each, and an updated campaign does not have that ruler. Each is named;
- fields a migrated entry may lack, each with the measurement that showed it: fields the game fills in by itself when it loads the save (a character's ethnicity, for one), fields the game leaves out of its own entries of that kind (a rite made in play has no rite type), and shapes the game writes itself in old saves and new alike (a title with no land has no capital);
- kinds of entry the record has too few of to compare: not checked, which is not the same as clean.
- a dead character still filed among the living, whose domain lists titles others hold. The game writes such a character, and keeps him unchanged in its own re-save of an updated save, so this is not a warning.

### What the game will log

Each of these is a kind of line the current game writes to its error log, with the predicted number of lines:

- `Unexpected DNA string length`: portrait data in an older format (needs a reference save);
- `Unexpected token`: fields the current game no longer has. Four of them are listed as info, not as lines the game will log as losses: the game converts them on load (measured on 1.20.1.2's re-save of an updated save, 2026-10-31, which carries none of them): `owner_influence` and `ready` in schemes, `localization_key` and `renamed` in landed_titles. `exposure_marker` and `exposure_type` in culture_manager are rejects: the re-save carries neither because the game drops them, and with them the innovation each culture was learning. The R26 rule carries that innovation into the field the current game reads, and the lint line says so;
- `Failed to read key reference`: names of modifiers, perks, innovations, artifact looks and the like that the game and the active mods no longer define;
- `Unknown on action`: queued events waiting on trigger points the game or the active mods no longer have;
- `is not a valid title template`: titles the current game no longer defines, which load without a name;
- `Duplicate landed title name`: follows from the nameless titles above;
- `Unknown dynasty template`: dynasties whose template the game no longer has;
- `Failed to fetch a valid culture`: cultures the game's own scripts use that the save does not have (names only).

Everything but the first two needs the game folder.

### Unknown names

- key names the game and the mods do not know, compared against the reference save, the game itself, its script files and the active mods.

## Exit codes

| Code | Meaning |
|---|---|
| 0 | done, with no error from the updater itself. The save can still carry thousands of predicted log lines; that is reported, not an error |
| 1 | bad input (a missing file, a save the tool cannot read, an unknown or refused rule selection) |
| 2 | refused: the output exists, or would overwrite the input |
| 3 | the written file failed verification; nothing was written |
| 4 | the checks found an error. `migrate` still writes the output so it can be inspected |
| 5 | a patch failed: `migrate` prints why and writes nothing; `check` exits 5 when a patch would fail |

`soak` has exit codes of its own; see [soak](soak.md).
