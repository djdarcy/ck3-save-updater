# game_data

This folder holds the facts the tool ships about other people's builds: game versions and mod builds. Each fact has a kind, a build it describes, and a way it was obtained (a names-only copy of the build's files, measured from a save the game wrote, or kept by hand).

**One rule:** `game_data/<kind>/<build>/`. Kind comes first, so two builds of one kind are sibling folders you can compare side by side in a diff tool. Every build is a folder, spelled `<product>_<version>` (`vanilla_1.21.0`, `epe_1.6.0`). Each build folder holds a `manifest.toml` that lists its files and says where they came from. The files inside two builds of one kind have the same names, so a diff of the two folders shows what changed.

| Kind | What a build holds | Written by |
|---|---|---|
| `fields/` | `fields.json`: which fields each kind of entry carries | `scripts/make_field_baseline.py` |
| `genes/` | `common/genes/*.txt` (names only) and a `table.toml` | `scripts/gene_table.py` |
| `titles/` | `common/landed_titles/*.txt` (names only) and a `table.toml` | `scripts/title_table.py` |
| `slots/` | `slots.json`: building slots per province | `tests/one-offs/make_slot_table.py` |
| `created_at_load/` | `titles.txt`: titles the game creates by itself when it loads a save this tool wrote | `tests/one-offs/make_created_at_load.py` |
| `successors/` | `from_<older build>.toml`: what each older building becomes | kept by hand |
| `costs/` | `costs.json`: each building's gold build cost in an old build, for players who no longer have its files | `scripts/build_cost_table.py` |
| `map/` | `water.json`: which land provinces touch a sea zone, a river province or a lake, with the hashes of the map files it was read from | `scripts/map_water_table.py` |

`gamedata.py` finds a kind's folder and its builds. How a reader picks a build for a save (by its version line) stays with the reader. A test checks that the built wheel ships exactly the files the manifests name.

The sections below are the three folders' notes from before the move, kept as they were written, with their paths updated.

## fields (formerly `baselines/`)

This folder holds one file per game version, recording the shape of a save that version wrote.

For each kind of database in a save, such as `faiths/database` or `living`, the file records how many entries there are. For each field it records the share of entries that carry it, and the share that leave it empty. It records names and shares, never values. Which fields exist is stable for a game version, while values belong to one moment. This lets lint's field check work for a player who has no reference save.

- `vanilla_1.20.1.2/fields.json` is the record for 1.20.1.2.
- `vanilla_1.21.0/fields.json` is the record for 1.21.0.

### Who reads it

`baselines.py` loads the files through `gamedata.py` (`load_baseline`, and `shipped_versions` for the list). `lint.py` uses it when there is no reference save of the save's own version. `scripts/make_field_baseline.py` writes a record from any save the game wrote itself; a fresh game, saved once, is best.

## genes (formerly `known_genes/`)

This folder holds names-only copies of the face gene definitions of old game builds and old portrait-mod builds.

A face in a save is a string of gene values, and reading it needs the list of genes the save's builds had. A player usually no longer has those old builds. So the tool ships their gene files, stripped to names (gene, template, index), and reads old faces with them. The face rule reads them when the player passes `--face-changes known-genes`.

- `vanilla_1.8.2/` holds the game's own genes from 1.8.2.
- `cfp_3.1.11/` holds Community Flavor Pack's genes.
- `epe_1.6.0/` holds Ethnicities and Portraits Expanded 1.6.0.
- `epe_2022-12_tail/` holds three genes that the December 2022 build of that mod added after 1.6.0's last gene.

Each folder has `common/genes/*.txt`, and all but the tail have a `table.toml`. The table records the name, version, Workshop id and source, and which mod files the folder stands in for. `scripts/gene_table.py` writes them.

### Who reads it

`dna.py` defines `KNOWN_GENES` (now `game_data/genes`) and `load_tables`. The face rule in `rules/faces.py` uses them through `dna.py`.

### Oddities

`epe_2022-12_tail/` has no `table.toml`. It is wired by a fixed `KNOWN_TAILS` list in `dna.py`, so it takes a different route from its siblings. `deadtitles.py` borrows `load_tables` and `table_label` from `dna.py`, so a loader used by two folders sits in the face module. Its name is not `<product>_<version>`: it is the genes one build appended, not a build of its own.

## titles (formerly `known_titles/`)

This folder holds a names-only copy of an old game version's map of titles.

A 1.8 save refers to titles that 1.20 removed or moved. Deciding what to do with each one needs the old map, which a player has only if they still have the old game installed. So this folder ships the old map as title keys, their nesting, and each barony's province, with no other values. The dead-title rule uses it when the player gives no `--old-game-dir`.

- `vanilla_1.8.2/` holds `common/landed_titles/*.txt` from 1.8.2 and a `table.toml`. The table names the game line the folder covers, 1.8.

`scripts/title_table.py` writes it.

### Who reads it

`deadtitles.py` defines `KNOWN_TITLES` (now `game_data/titles`) and picks the table whose game line matches the save's version.

### Oddities

It has the same shape as `genes/`, and `deadtitles.py` borrows `load_tables` from `dna.py` to read it. Only the 1.8 line has a built-in map today. A save from another old line needs `--old-game-dir`.

## slots, created_at_load, successors

- `slots/vanilla_1.20.1.2/slots.json` (formerly `known_slots/1.20.1.2.json`): 1.20's building slots per province, counts only, so a row copied from a 1.21 reference gets a 1.20 holding without the old game. `downshape.py` reads it.
- `created_at_load/<build>/titles.txt` (formerly one `known_titles/created_at_load.json` keyed by version line): one title per line, sorted. Lint reads the build whose version line matches the reference's. Each list is one save's measurement (its manifest names the saves), and another campaign may see the game create a different set.
- `successors/vanilla_1.21.0/from_vanilla_1.20.1.2.toml` (formerly `successors/successors_1_21.toml`): what each 1.20 regular building becomes in 1.21, kept by hand. `carry_1_21.py` reads it.

## How it ships

`pyproject.toml` ships `game_data/**/*` as package data, and a test compares the built wheel's files with the manifests both ways: nothing shipped that no manifest names, nothing named that is not shipped.
