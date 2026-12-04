# Changelog

All notable changes to ck3-save-migrator are documented here.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/), and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [0.6.202] - 2026-12-04

### Changed
- Development only: three hand-run checklists.

## [0.6.201] - 2026-12-04

### Changed
- The docs name all four questions an update can ask, how to answer them from a file, and what `status` lists. They say which tribal buildings are carried, what the report says about a raised settlement's food, and where `-v` goes on an edit.

## [0.6.200] - 2026-12-04

### Changed
- Development only: a hand-run checklist for 0.6.197's report lines.

## [0.6.199] - 2026-12-04

### Changed
- Before your first load, the plan also names the questions the second run will ask. One answers file can hold the answers for both runs.

## [0.6.198] - 2026-12-04

### Added
- `ck3update status` lists the questions your update will ask, with each one's answers.
- `--auto @answers.txt` reads your answers from a file. A sample is in `docs/examples`.

## [0.6.197] - 2026-12-04

### Changed
- For each settlement the update raises, the report now gives where it settles with its food met and with none, how many districts hold at each, and the food its new size asks. Before, it gave the fed figure alone for most holdings. The report's header says what a missing point of food costs.

## [0.6.196] - 2026-12-04

### Fixed
- `set-house` keeps the mark game 1.21.1 puts on a character of their mother's house. It adds the mark when a character joins their mother's house and removes it when they join another.

## [0.6.195] - 2026-12-04

### Changed
- Development only: tests and probes.

## [0.6.194] - 2026-12-04

### Fixed
- `-v` works anywhere on a `ck3update edit` line.
- An edit on a save that is already as you asked now says so plainly and succeeds, instead of printing an error.
- `set-house "of <name>"` looks among the character's own relatives first and says who the person is to them.
- `repair-artifacts` counts the people in a scope the same way for every scope.

## [0.6.193] - 2026-12-04

### Changed
- Development only: the test suite runs in CI again. One test of the game-window helpers needs Pillow, which is not a dependency, and is now skipped on a machine without it. A test of the game's building rules follows the 1.21.1 update, which lets only rulers with a royal household (feudal, clan and administrative rulers, among others) build in the ducal residence.

## [0.6.192] - 2026-12-04

### Changed
- Development only: comments, checklists, test notes and development scripts that named commits by hash now name the same commits by their hashes after a history rewrite. The links at the foot of this file follow as well.

## [0.6.191] - 2026-12-04

### Fixed
- `--auto lost_buildings=strict` is now honoured on a save where no settlement needed raising. Before, the answer was only consulted when a holding grew, so such a run kept `grow`'s other choices: later replacements, and buildings kept though their culture could not build them.
- The report now names each old building it could not place, with the reason, and each building kept though its culture could not build it new. Before, it counted them by kind only. Long lists stop at 40 names and give a count of the rest.

### Changed
- The report says once, at the top, how long a raised settlement keeps all its districts (about 21 years at the game's listed rate), instead of repeating the same figure on every holding's line.

## [0.6.190] - 2026-12-01

### Changed
- `set-house` can take its house from a dead character named by name ("of Belet Bulanid"), not only by id. When a name fits several people, living or dead, the edit lists them and asks for more.

### Fixed
- A dynasty with no name of its own no longer shows an internal key as if it were its name.

## [0.6.189] - 2026-11-30

### Added
- A new edit, `set-house <character> <house>`, moves a character into another house: a parent's, a relative's, or one you name. The output says when that also changes their dynasty. Their culture is written so they keep the one they have today. With `--with-children`, their children of the old house move with them. Like every edit, it can be reverted.
- An edit can now take an optional switch such as `--with-children`, for people who write their own edits.
- The artifact scope `house <name>` accepts a house's own name, not only one of its members.

## [0.6.188] - 2026-11-30

### Fixed
- `ck3update edit` now opens a save the game wrote uncompressed, as the documentation already said it did. It used to refuse such a save as "binary". The edited copy is written compressed, which the game reads as well, and the output says so.

## [0.6.187] - 2026-11-30

### Added
- A new edit, `repair-artifacts <scope>`, restores worn artifacts to full durability in one go: yours (`mine`), your realm's, everyone outside it, everyone, one character's, one house's or one dynasty's. An artifact already at full is left alone, and nothing is set above an artifact's own maximum. Artifacts still wear down afterwards as the game decides. Like every edit, it can be reverted.

### Fixed
- The editor now sees every artifact in a save. It used to miss artifacts written in an unusual layout: 55 of 4,757 in one campaign. It also shows at most ten change lines per edit, with `-v` for the rest.

## [0.6.186] - 2026-11-29

### Added
- A test checklist for playing the updated saves in 1.21: who holds what, the carried buildings, the raised settlement sizes and the `lost_buildings` question, checked in the game's own panels.

## [0.6.185] - 2026-11-29

### Changed
- The report's estimate of how long a raised settlement keeps all its districts is given in years, and said to be an estimate at the game's listed rate, if nothing changes.

## [0.6.184] - 2026-11-29

### Added
- The report says, for each holding whose settlement size was raised, where its size will settle with everything it carries and its food supplied, how many of its districts will still have room there, and about how long the others stay active before the size falls. Galway, for example, is raised to 550 and settles near 400. Three of its four districts hold for good, and the fourth stays active for about 250 months.

### Changed
- Border forts are carried where the game allows them: in a county on the edge of its ruler's realm, other than the realm's capital county. The update reads which counties border each other from the game's map, and who each holder's top liege is from the save. Before, it could not tell, and refused them all.

## [0.6.183] - 2026-11-29

### Changed
- Development only: one reader for a province's terrain, shared by the building carry and the settlement-size estimate. It reads the game's terrain files by their structure, so a mod's file laid out differently is read correctly. Scripts behind the new tracking document of what the update carries into 1.21.

## [0.6.182] - 2026-11-29

### Changed
- The 1.21 update reads your cultures' traditions, pillars and innovations, and each province's terrain, so a building that needs a particular culture or kind of land is carried where the game allows it. Before, the update could not tell, and refused them.
- Under `grow`, an old building whose replacement your culture could not build new in 1.21 is still carried, when nothing else can take its place. The game keeps such a building when it loads a save. The report names each one. On the founding campaign these are the 29 peat quarries, which become turbaries, Galway's among them; Irish lacks the Wetlanders tradition that 1.21 asks for to build one. `strict` leaves them out.
- The district check counts such buildings on their own line, not as errors.

## [0.6.181] - 2026-11-29

### Added
- A new question, `lost_buildings`, for holdings that carry more districts from your old buildings than the new game's settlement size has room for. The default, `grow`, raises the settlement's size to the lowest level that holds them all, and never lowers a size. `strict` keeps the new game's sizes, takes each old building's first replacement only, and names the districts that do not fit as lost. Answer it in advance with `--auto lost_buildings=grow` or `--auto lost_buildings=strict`.
- A holding's districts are listed with the ones whose old buildings cost the most first. When a settlement later shrinks and loses a slot, the game makes the last district in the list inactive, so the one you spent least on goes first. The 1.20 building costs ship with the tool, because a player who has updated no longer has the 1.20 game's files.
- The update's report lists each holding whose size was raised, with the size it had and the size written, split between your realm and the rest of the world.

### Fixed
- The land check's summary no longer calls every barony that stays with its holder a realm capital. It now counts the realm capitals and the baronies filed under their map county apart.

## [0.6.180] - 2026-11-29

### Changed
- Development only: the version test no longer fails between a version bump and its commit, and still fails on a committed tree whose version string is out of step. A page for choosing what each removed 1.20 building becomes in 1.21 is built by a new script; it shows each old building beside its candidates by picture, numbers and name.

## [0.6.179] - 2026-11-29

### Changed
- The 1.21 update checks more of the game's own rules when it carries your old buildings into the new districts, so that each replacement chosen for an old building can take effect.
- The update reads from the game's map which provinces touch the sea or a major river. A port is allowed in a coastal or riverside county capital, as the game allows it. Before, the update could not tell and refused every port.
- The update reads the ruler's government and the culture's innovations, so a tribal building or one that needs an innovation is carried where the game allows it. Before, they were all skipped.
- When an old building's first replacement is not allowed in a holding, the update tries the next replacement in its table.
- A district is kept even when the district the game asks for before building it is missing, such as a manor without villages. The game keeps such districts when it loads a save. The district check no longer reports them as errors.
- With today's table of replacements, the founding campaign keeps 1,993 old buildings, up from 1,915. Most old buildings still wait for their replacement to be chosen. Once a replacement is chosen for each, these checks are what let them through: measured with the proposed replacements, 7,053 buildings instead of 3,496.

### Note
- With the proposed replacements, 551 holdings on the founding campaign would carry more districts than their province has slots. The districts past the slot count are named in the report. The next step will let the update raise a settlement's size so they fit.

## [0.6.178] - 2026-11-29

### Fixed
- The update's report no longer says that a barony the new map moved into a neighbouring county will go to that county's count at the first load. Since 0.6.177 the update files it under that county and its lord keeps it, and the report's land check now says so.

## [0.6.177] - 2026-11-29

### Fixed
- When the new map moves a barony into a neighbouring county, the update now files it under that county and leaves it with the lord who held it. Before, the barony stayed filed under its old county, and the game took it from its lord at the first load and gave it to the county's count. On the founding campaign nine baronies keep their lords, among them Aqmescit (Karacik). If a future game version will not let a lord keep such a barony, it goes to his family instead (his spouse, a child who is not his heir, his heir, a brother or sister, a parent), or to the county's count when nobody qualifies.

## [0.6.176] - 2026-11-29

### Changed
- `ck3update tools run holders --capitals` now tells apart a county capital someone else holds, an unheld capital with no holding yet (the game builds one at the first load and gives it to the count), and an unheld capital that has a holding.

## [0.6.175] - 2026-11-29

### Added
- For maintainers: `ck3update tools run probe` writes a test copy of a save with one province's districts, slot limit, settlement size and met needs set as asked, for probing the game. `--read` shows a province as a save holds it.

## [0.6.174] - 2026-11-29

### Changed
- For maintainers: `scripts/identity.py ARM --build` builds a test save without lint (about a third quicker), for checks that only read it, kept apart from the recorded results. `holders --displaced` now calls a court bad only when its host is dead or holds no land.

## [0.6.173] - 2026-11-29

### Fixed
- For maintainers: the game-run harness now checks that the debug console has closed before it closes the game, and sends no key or click while the console is open. Before, a click meant for the game's menu could land on a console button.

## [0.6.172] - 2026-11-29

### Added
- `ck3update tools run holders before=A after=B --displaced` shows, for every county that changed hands between two saves, where its old holder went: still landed, at a court, or at no court. It also shows what became of those rulers' own vassals.

## [0.6.171] - 2026-11-29

### Added
- For maintainers: `scripts/checks.py` runs a unit's checks, each with its expected result, against one build of the test saves, and prints PASS or DIFF for each (`scripts/identity.py --checks` builds first). `scripts/identity_bisect.py` finds which commit of a batch changed a test save's output, reusing earlier runs.

## [0.6.170] - 2026-11-29

### Fixed
- Where the new map adds a barony inside one of your counties, and the update brought in a ruler from the new game who holds it alongside land elsewhere, the barony now stays in his family inside your realm. It goes to his wife or husband first, then a child who is not his heir, then his heir, then a brother or sister, then a parent. Each must be alive, an adult, without land of their own, and allowed to hold land under your realm's laws. Whoever takes it becomes your count's vassal with a court of their own. When nobody qualifies, the count takes it. On the founding campaign this keeps six baronies in their families.
- A baron who holds only a barony inside a county now serves that county's count, as a game started fresh has it. On the founding campaign this moves two barons on the 1.8 route and two on the 1.20 path.
- Baronies your own lords hold inside other lords' counties are kept as they are, as in your save, and listed in the report. The game keeps them too.

## [0.6.169] - 2026-11-29

### Added
- `ck3update lint` now reports, as an error, any vassal agreement whose vassal holds no land. A game started fresh never has one, so each one found is a fault in the save. It can be run on its own with `lint --check vassals_hold_titles`.

## [0.6.168] - 2026-11-28

### Fixed
- Updating a 1.20 save to 1.21 now removes the vassal agreements the save already carries for characters who hold no land. A game started fresh never has these, and the game keeps them once loaded. Each one removed is named in the report. A character left with no court joins his lord's court, if that lord holds land. Otherwise the report says he is at no court. On the founding campaign's 1.20 save this removes 18, made by an earlier version of this tool.

## [0.6.167] - 2026-11-28

### Fixed
- Updating to 1.21 no longer copies a vassal agreement from the new game for a character who ends up holding no land. That happened when his land stayed with your campaign's own lords, or went to them in the update. A game started fresh never has such an agreement, and the game keeps it once loaded. Each one removed is named in the report. A character left with no land and no agreement now joins his former lord's court, or the court that lord went to. On the founding campaign this removes 58.

## [0.6.166] - 2026-11-28

### Changed
- When two lords have an equal claim to a redrawn county on every count the update weighs, it now looks at two more things, in this order. First, held land: who has more of his part of the county actually held by someone, so the fewest people are disturbed. Then territory: who held more of the other counties under the county's new duchy. Only a tie on both still leaves the county as it is, and the report says so. A win decided this late does not take a county from someone who already sits in it. On the founding campaign this settles Stablo for the lord who held it, so the updated saves are unchanged.

## [0.6.165] - 2026-11-28

### Fixed
- Where the new map makes a county from land your campaign held, and the update would have given it to one of your lords while another of your lords controls more of it, the county now goes to the one with the better claim. A win on the capital's land alone does not move a county from someone who already sits in it. The lord who would have had it keeps every barony he held there, as he holds it, so his own lands do not move into the other lord's realm. On the founding campaign this settles the last four such counties, among them Grosseto, which returns to the count who held Orbetello before the update. The report names, for each, the reason and the titles the other lord keeps.

## [0.6.164] - 2026-11-28

### Fixed
- Where the new map draws a county mostly over land your campaign's realm controls, but a ruler from the new game holds it, the county now goes to your lord. On the founding campaign this settles 79 counties that kept a new-game ruler before. A ruler who loses his only lands this way joins the court of the lord who took his county. Before, a ruler from the new game who also held titles that are not in the updated save was left at no court.

## [0.6.163] - 2026-11-28

### Fixed
- Where a baron of the new game holds only the capital barony of a county your campaign holds, and he is that county's vassal, the capital now goes to the count and the baron joins the count's court, named in the report. Before, the game took the barony at the first load anyway, without saying so. On the founding campaign this is Slupsk.

## [0.6.162] - 2026-11-28

### Fixed
- Where the new map makes a county out of land your campaign held in more than one old county, and one of your barons holds its capital, he now becomes its count under the lord with the better claim, instead of the county going to a ruler from the new game. That ruler keeps his other lands. On the founding campaign this is Verdun and Castellane.

## [0.6.161] - 2026-11-28

### Fixed
- A new county nobody holds land in now also goes to the lord who controls its capital's land when two lords are otherwise even, instead of being left to the game. The report says, for every county the update creates this way, what decided it. On the founding campaign, updated from 1.20, this is Andechs.

## [0.6.160] - 2026-11-28

### Fixed
- Updating from 1.20, the new 1.21 counties whose land nobody holds yet are now created by the update for the lord whose realm controls that land, instead of being left for the game to hand out at the first load, where it sometimes chose another lord. Their capitals are left for the game to build. On the founding campaign this is 15 counties.

## [0.6.159] - 2026-11-28

### Fixed
- Where a ruler from the new game holds the capital barony of a county your campaign holds, the capital now goes to the county's count in the updated save, as the game itself would do at the first load, and the report names the ruler who gave it up. It is done only when that ruler keeps other land. On the founding campaign this is four capitals in the east held by the emperor.

## [0.6.158] - 2026-11-28

### Changed
- The update report no longer counts a county's capital as unheld when its land has no holding yet. The game builds the holding and gives it to the count when it loads the save, and the report now says so on one line. A capital that has a holding and nobody holding it is still listed by name.

## [0.6.157] - 2026-11-28

### Fixed
- A county the update creates now goes to the lord the settlement rule picks when he has more of its land or holds the title above it, even if someone else would have been named by the old rule; whoever gives way keeps every barony he held there, and the report says so. On the founding campaign, updated from 1.20, this is Bogen and Echternach.

## [0.6.156] - 2026-11-28

### Fixed
- The toolbox's `arenas` finds the game the way the rest of the tool does (`--game-dir`, then `CK3_GAME_DIR`, then Steam's own records) instead of one machine's folder.

## [0.6.155] - 2026-11-28

### Fixed
- A county the update creates for 1.21 now goes to the lord with the better claim by the settlement rule, not always to whoever holds its capital barony; the capital's holder then takes another barony of the county as that lord's vassal. On the founding campaign, updated from 1.20, Vianden now goes to Julienne, as ruled, with Jacques on Diekirch.

## [0.6.154] - 2026-11-28

### Added
- A new toolbox tool, `arenas`, compares an update's output with the settlement rule for every county the new map re-cuts: how many agree, and for each one that does not, who the rule gives it to and who the output does.

## [0.6.153] - 2026-11-28

### Fixed
- Where the new map re-cuts a county and the rule gives it to another lord with more claim to it, that lord now gets the county and its capital, and the old count takes another barony of the county as his vassal. Before, the old count kept the county. On the founding campaign this is Bouillon.

## [0.6.152] - 2026-11-28

### Fixed
- Where the new map re-cuts a county your campaign holds, its count keeps it, and someone else holds its capital, the two now trade: the capital goes to the count and its holder takes another barony of the county in exchange, as the count's vassal. Before, the game took the capital from its holder at the first load. On the founding campaign this is Viennois.

## [0.6.151] - 2026-11-28

### Added
- Development: the scripts behind three reads on 1.21's settlement size and building needs, and three earlier probes the index of development scripts already named; the index lists all 477.

## [0.6.150] - 2026-11-28

### Added
- Development: a script that starts the old game (1.20.1.2) beside 1.21, in its own user folder, for comparing a campaign in both versions; and the probe that wrote Galway's lost buildings back as 1.21 districts past the slot limit, and with a raised settlement size.

## [0.6.149] - 2026-11-28

### Changed
- The tools guide lists each toolbox tool by the question it answers, and `lint --check` is described in the lint guide.

## [0.6.148] - 2026-11-28

### Added
- Development: `tests/one-offs/INDEX.md` lists every development script by the question it asks, built by `scripts/one_offs_index.py` from two tables; `--check` says when the index is out of date.

## [0.6.147] - 2026-11-28

### Added
- A new toolbox tool, `logs`, reads the game's logs: repeated messages folded into families with their counts, two runs compared, or one log read as a listing.

## [0.6.146] - 2026-11-28

### Added
- The toolbox's `holders` answers five more questions: `--realm` (everything one ruler's realm holds), `--dejure` (de jure lieges compared across saves), `--created` and `--removed` (titles one save has that another lacks), and `--capitals` (counties whose capital barony is unheld, held by someone other than the count, or unmarked).

## [0.6.145] - 2026-11-28

### Added
- The toolbox's `record --kind` compares a whole database across saves, its entries joined by a field you name, and shows which entries changed, appeared or went.

## [0.6.144] - 2026-11-28

### Added
- A new toolbox tool, `databases`, compares saves database by database: how many entries each one holds in each save, and with `--fields`, what share of its entries carry each field. A save that lacks a database shows "-", never 0.

## [0.6.143] - 2026-11-28

### Added
- Development: a vendored copy of dazzlecmd-lib's catalogue of folder-link kinds (junctions, symbolic links and the like), hash-checked; nothing uses it yet.

## [0.6.142] - 2026-11-28

### Added
- `ck3update lint --check NAME` runs only the named checks, and `--list-checks` lists them. Every check left out is listed as skipped in the report, so a short report is never mistaken for a clean one.

## [0.6.141] - 2026-11-27

### Added
- Development: a template for new probe scripts (`tests/one-offs/_template.py`).

## [0.6.140] - 2026-11-27

### Added
- Development: a red-green harness (`tests/harness/redgreen.py`) that breaks the code on purpose in a temporary copy, never in the working tree, and checks that the tests notice; 24 earlier audits are kept as its mutant lists.

## [0.6.139] - 2026-11-27

### Fixed
- Development: the guard that keeps test-run cleanup from following a folder link works on Python 3.11, and refuses to continue instead of skipping the check.

## [0.6.138] - 2026-11-27

### Added
- Development: `scripts/rewrite_hash_refs.py`, which rewrites references to commits in the project's documents after a history rewrite, now lives in the project.

## [0.6.137] - 2026-11-27

### Fixed
- The same holds for a county an earlier version of this tool left with its capital in a baron's hands while someone else held the county. That baron now becomes its count, as the holder's vassal. When updating from a 1.20 save of the founding campaign, this is Fengzhou.

## [0.6.136] - 2026-11-27

### Fixed
- Where the new map re-cuts a county your campaign already holds, and one of its barons holds its capital, that baron now becomes the county's count, as the vassal of the lord who held it. Before, the lord kept the county while the baron kept the capital, and the game took the capital from the baron at its first load. On the founding campaign this is Venaissin.

## [0.6.135] - 2026-11-27

### Fixed
- A barony the new map moves to another county now moves there with its holder when it is not that county's capital, even where the new game's own files would have made it the capital. Before, such a barony was left under its old county, on the assumption that the game would hand it to the new count. On the founding campaign this is Yichun and Marka, and one more barony when updating from a 1.20 save.

## [0.6.134] - 2026-11-27

### Fixed
- Every county you or anyone holds now has exactly one capital marked in the updated save. Before, updating left 141 counties with none, two with two, and some with an old mark on the wrong barony. The game then chose a capital itself at its first load, gave it to the count, and whoever else held that barony lost it.
- A county's capital is the one your campaign had there, even where the new map renamed the barony. Where the count already holds it, nobody is moved. Several swaps and one promotion that earlier releases made are no longer needed, and each holder keeps his own barony.
- When a title of yours is split, a successor county that goes to the holder of its capital now takes that barony with it.
- The report names each county where someone other than its count still holds the capital. On the founding campaign that is seven, to be settled in later releases.

## [0.6.133] - 2026-11-27

### Fixed
- A run patch whose program runs past its time limit is now stopped together with every process it started. When the tool ran from a Python virtual environment on Windows, only the launcher was stopped. The real program lived on for a moment and still held its log file, so the update could fail with a file-in-use error while cleaning up.

## [0.6.132] - 2026-11-26

### Fixed
- In the same case, where the lord who keeps such a successor county is himself only a count, he and the baron now swap. The lord takes the capital, and the baron takes another barony in the county, so neither loses land at the game's first load. On the founding campaign this is Soana and Segni.

## [0.6.131] - 2026-11-26

### Fixed
- When a title of yours that the new map splits has a successor county whose capital barony one of your barons holds, that baron now becomes the county's count, under you or under the nearest ruler above him who outranks a count. Before, the whole county went to you while the baron kept the capital, and the game took the capital from him at its first load. On the founding campaign this is Corfu, and Gaeta when updating from a 1.20 save.

## [0.6.130] - 2026-11-26

### Fixed
- A county keeps the capital barony your campaign gave it, wherever that barony is still in the county after the new map re-cuts it. Your save may carry a capital from the version the campaign started in (Provence's is Toulon, where 1.21's files list Marseille first), and the game honours it. Only a county whose old capital has left it takes the new map's capital. Who holds a re-cut county is now decided with that capital in mind.
- The check "capital barony held by someone other than the count" reads each county's capital from your save, so it no longer warns about counties whose real capital the count holds. On the founding campaign it falls from 28 warnings to 16, and from 24 to 11 for a 1.20 save.

## [0.6.129] - 2026-11-26

### Fixed
- The last six of those barons are kept landed too. Where the lord who wins such a county is himself only a count, he and the baron swap: the lord takes the capital, and the baron takes another barony the lord holds in the same county. The baron stays the lord's vassal.

## [0.6.128] - 2026-11-26

### Fixed
- When the new map makes a county whose capital barony one of your campaign's barons holds, and another lord wins that county, the baron no longer ends up landless at the lord's court. He becomes the county's count instead, as that lord's vassal, or as the vassal of the nearest ruler above him who outranks a count, and he keeps his vassal contract. On the founding campaign this keeps 25 barons landed who used to lose everything; six more cases, where a swap of baronies inside the county is the answer, come in a later release.

### Changed
- The licence file is now `LICENSE.md`, so GitHub shows its headings and section links. Its text is unchanged.

## [0.6.127] - 2026-11-26

### Changed
- Development: comments, a checklist and three development scripts that named commits by hash now name the same commits after a history rewrite gave them new hashes.

## [0.6.126] - 2026-11-26

### Added
- When repairing a save the game already converted to 1.21 (with `--witness`, your last 1.20 save), the update now checks for land your realm held before and someone outside your realm holds after every other repair. It lists each such title and asks what to do. By default you get a pressed claim on its county, so you can take it back by war. Answer `--auto lost_land=strict` to have it only reported. Without a witness it says that nothing was checked. On the founding campaign the repairs give everything back, so there is nothing to claim.

## [0.6.125] - 2026-11-26

### Added
- A new toolbox tool, `relations`, compares two saves relation by relation: who employs whom, each title's holder and liege, each vassal contract, each claim and heir. For each one it says whether it was kept, changed or lost, and it lists claims and contracts written on only one side.

## [0.6.124] - 2026-11-26

### Changed
- A run patch that names a development script which acts on the game (one marked so in its source) now needs `acts_on_game = true` in its `[run]` table, as `tools run` needs `--acts-on-game`. Without it the patch is refused before anything runs.

## [0.6.123] - 2026-11-26

### Removed
- Development: two scripts that printed one record of a save are gone; the toolbox's `record` does the same job.

## [0.6.122] - 2026-11-26

### Fixed
- Development: the scripts that clean up test runs and guard copies never walk, move or delete through a folder link.

## [0.6.121] - 2026-11-26

### Added
- A new toolbox tool, `census`, compares two saves by history id: the id a character has in the game's history files. It counts how many of a reference save's historical characters are missing from your campaign, and how many of those hold land, serve at a court, or are family of someone you have. `--list` names the landed ones.

## [0.6.120] - 2026-11-26

### Changed
- `ck3update tools list` now shows the toolbox: the read-only tools that ship with the package, `record` and `holders`. The project's couple of hundred development scripts are listed with `tools list --dev`, or when `CK3UPDATE_TOOLS_ALL=1` is set. `tools run` runs a tool of either kind by name, and the toolbox works in an installed package.

## [0.6.119] - 2026-11-26

### Changed
- Updates are about a third faster. The step that finds where each part of the save begins and ends now runs inside Python's own pattern matcher. The results are the same.
- The tool now needs Python 3.11 or newer. On Python 3.10, pip will not install this version; install a newer Python from python.org first.

## [0.6.118] - 2026-11-26

### Fixed
- The toolbox's `record` finds every record it is asked for, wherever and however it is written in the save, and says when a record occurs more than once. Before, it could answer "not found" for a record that was there, and showed only one of two records held under the same key. It now also prints how many entries it searched. New: `--county c_name` for a county's own record, `--fields` to show only the fields named, and a title's holder shown with his name.

## [0.6.117] - 2026-11-25

### Added
- Internal, nothing uses it yet: the tool can now list every county a new map re-cuts, and trace each part of it back to the barony and county it was in your earlier save and who held it. The rule for who holds re-cut land reads these. It also finds counties where an earlier update left someone other than the count holding the capital barony.

## [0.6.116] - 2026-11-25

### Added
- Internal, nothing uses it yet: the rule for who holds a title that a new map makes from parts of old ones is now one function, kept apart from the rest of the tool. It is tested on 55 real cases from the founding campaign. The next releases will switch each part of the update over to it, one at a time.

## [0.6.115] - 2026-11-25

### Added
- The report lists `claim_conflicts`: every place where two parts of the update wanted different answers for the same title, liege or court, with both answers and which one won. Until now the order the parts ran in decided it without a word. The list changes nothing in the save. On the founding campaign it shows four counties settled one way before another rule could give them to the holder of the title they replaced.

## [0.6.114] - 2026-11-25

### Fixed
- When 1.21 splits one of your counties into several, the new counties now keep what you built there. Each one takes the old county's development, control, culture, faith and fertility. It also takes the old county's timed modifiers, with their expiry dates. Before, they started from a new game's values; on the founding campaign c_tivoli's development of 27 became 8 to 10 in its three successors. A modifier from a councillor's task goes only to the county that now holds the old capital barony. If that barony is gone, the report names the dropped modifier.
- Lint names a county whose development or fertility is below that of the county it replaced.

## [0.6.113] - 2026-11-25

### Added
- Updating a 1.20 save to 1.21 now creates the counties 1.21 carved out of counties that still exist, where your campaign's people hold land in them. Each goes to whoever holds its capital barony, else to the holder of the county the land came from, under the nearest liege above a count. Every other baron keeps his barony. Each county starts from the development, control, culture and faith of the county it came from. Left to the game, these counties are created empty, at development 0, which they keep for years, and their baronies are taken for one holder. On the founding campaign this creates 50 counties and keeps every baron's land.
- Lint names a county whose capital barony someone other than its count holds. A new game has none, and at its load the game takes such a barony from its baron.
- Lint finds a county written twice in the save's county records, which no game-written save has.

## [0.6.112] - 2026-11-25

### Changed
- Internal: the game-run harness refuses to start a run that needs real input to the game while the Windows desktop is locked, since such a run could start the game and never close it. Nothing a player runs changes.

## [0.6.111] - 2026-11-25

### Changed
- Internal: `scripts/identity.py` keeps its accepted results in the project's notes, under version control, and its large outputs where they were. Nothing a player runs changes.

## [0.6.110] - 2026-11-25

### Fixed
- The toolbox's `record` finds titles again. `--title` printed "(not found)" for every save, because the game writes the title database without indentation and 1.21 puts the title's type on the same line as its key.

## [0.6.109] - 2026-11-25

### Changed
- `ck3update cache where` now lists every kind of file the tool keeps between runs, with its count and size. Before, it counted only the save block maps, so it could report an empty cache that was not empty.
- `ck3update cache clear` now removes every kind of kept file, including the toolbox's readings of saves, which it used to leave behind. Name one or more kinds to remove only those: `cache clear lint`, `cache clear toolbox`, `cache clear plans` or `cache clear indexes`.

## [0.6.108] - 2026-11-25

### Changed
- Updates are a little faster again: the step that carries buildings into 1.21's districts looks up each building family's levels once, not once per holding. The updated save is unchanged.

## [0.6.107] - 2026-11-25

### Changed
- Updates are faster. A step that writes into the save no longer makes the next step re-read the whole file to find its sections. On the founding campaign's 1.20 save, those full re-reads fell from 16 to 9 per update, about a minute saved. The updated save is unchanged.

## [0.6.106] - 2026-11-25

### Changed
- An update against the same reference save is faster from its second run on. The check that compares each kind of entry with the reference save's now remembers the reference's side instead of counting it again. On a large campaign that check went from 97 to 66 seconds. The result of the check is the same. `ck3update cache clear` removes what is remembered, and `[cache] index = false` turns the remembering off.
- With `-v`, an update now prints how long lint and the land check took, as it already did for each rule.

## [0.6.105] - 2026-11-25

### Added
- The toolbox's `holders` (`python -m ck3_save_migrator.toolbox.holders`) shows who holds what across several saves. Ask it about a person, a list of titles, the largest holders, or who changed rank between two saves. It shows each person's liege and whether they are in the player's realm. It marks what differs from save to save. Each save is read once and remembered, so a second question is answered at once. It only reads.

## [0.6.104] - 2026-11-24

### Added
- A first tool in a new toolbox: `python -m ck3_save_migrator.toolbox.record` shows one record's fields across several saves, oldest first. It marks the fields on which the saves disagree. A record is a character (`--char`), a title (`--title`) or any database entry (`--path` with `--id`). Saves are given as `label=path`. It only reads, and it works on saves of any game version. It answers whether something that looks wrong after an update was already so in the original save.

## [0.6.103] - 2026-11-24

### Added
- Internal: `scripts/identity.py` runs the update on a fixed set of saves side by side and compares each result with the last one accepted. It compares the save's hash and what the tool printed. It remembers a result, so the same code on the same saves is not run twice. Nothing a player runs changes.

## [0.6.102] - 2026-11-24

### Changed
- `ck3update tools run <name> --help` is now safe on a script that has no help of its own. A script that parses its arguments still gets `--help` and answers it itself. A script that reads its arguments by hand could take `--help` as an input and act on it. For those, the command now prints the script's docstring and runs nothing. Every other argument reaches every script unchanged.
- A script that acts on the game now runs through `tools run` only with `--acts-on-game`. These scripts start the game, send input to its window, pause a running game to read it, or write in the game's folder under Documents. `tools list` marks each one. Running such a script directly with Python is unchanged. See [Tools](docs/tools.md#scripts-that-act-on-the-game).

## [0.6.101] - 2026-11-24

### Fixed
- The land check's prediction for baronies that change hands at the game's first load is now right when a 1.21 county the update adds holds them. Two baronies on the founding campaign were reported as "the game decides" and now read "change hands at load", which the game's own load confirms. The updated save itself does not change.

## [0.6.100] - 2026-11-24

### Fixed
- Updating a 1.20 save to 1.21 no longer deletes a noble-house title its holder had. 1.21 moved these titles down a tier, from duchy to county, under the same name. The update now gives the 1.21 county to the same holder. On the founding campaign this keeps four noble houses' titles.

## [0.6.99] - 2026-11-24

### Fixed
- Internal: the test harness closes the game reliably again. It presses Escape, then Exit Game, then Exit to Desktop with real input, about two seconds apart. The game ignored the old clicks, and its console has no quit command. Nothing a player runs changes.

## [0.6.98] - 2026-11-24

### Changed
- The land check's summary now says how many titles were not lost but succeeded by a title the same person keeps, beside the titles that are gone. The report lists them under `realm_titles_succeeded_by_same_holder`.

## [0.6.97] - 2026-11-24

### Changed
- Internal: the face-gene and old-map readers now find their shipped data through the same accessor as every other reader, and the rules page names the moved successor table's path. Nothing a player runs changes.

## [0.6.96] - 2026-11-24

### Added
- A new rule for updating a 1.20 save to 1.21: titles 1.21 removed, split, renamed or moved are settled before the game first loads the save. The game's own conversion deletes these, so their holders lost them and some vassals were cut loose from their liege. A title with one clear successor is renamed and its holder keeps it. A split title's successors go to its holder. On the founding campaign it settles 186 titles. A names-only copy of 1.20's map now ships with the tool for this.

## [0.6.95] - 2026-11-24

### Changed
- The land check now finds two more ways your realm can lose land. It lists titles your realm held that no longer exist, since the game deletes a title it does not define when it converts a save. It also lists people in your realm who held land and now hold none, whoever took it. Before, it counted only titles now held outside your realm, so a vassal left with nothing went unseen. The summary line names all three. `ck3update lint --before` and the update report both carry the new lists.

## [0.6.94] - 2026-11-24

### Changed
- The facts the tool ships about older game versions and mod builds now live in one folder, `game_data/`, under one rule: `game_data/<kind>/<build>/`. These are the field records, face gene tables, the 1.8.2 map, building slots, the titles a game creates at load, and the building successors. Two builds of one kind sit side by side, so comparing their folders shows what a version changed. Each build folder has a `manifest.toml` that lists its files and says where they came from. Updated saves come out byte for byte as before.

## [0.6.93] - 2026-11-24

### Added
- Measurement scripts under `tests/one-offs/thinking/`. One checks whether an update carries an id from a database whose numbering differs between game versions, such as faiths. Another lists the historical people an update could add (saints, and people the game's scripts name) with everything each refers to. The game-run script for testing can now take several saves in one run, letting the game play on between them. Nothing a player runs changes.

## [0.6.92] - 2026-11-24

### Added
- Measurement scripts under `tests/one-offs/thinking/`. One finds which historical people the game's scripts name, and which of them a save holds, read from the save's own table of historical characters. Another counts the county modifiers a new game's start gives, and whether each save carries them. A third reads settlement size and popular opinion across the saves of one played game. Nothing a player runs changes.

## [0.6.91] - 2026-11-24

### Added
- Measurement scripts under `tests/one-offs/thinking/` for the 1.21 economy and history. They compare trade markets and how much of each market's need is met, comparing a played save with the save it started from. Others count trade routes, saints, the struggle and important locations, and find which markets one save has and another lacks. Nothing a player runs changes.

## [0.6.90] - 2026-11-24

### Changed
- `ck3update lint --json` now writes every item of each finding under `items`, not only the first few examples. A count can then be checked against its list, and the full list used elsewhere. The examples stay as they were, and so does the lint section of an update's report.

## [0.6.89] - 2026-11-24

### Added
- A measurement script under `tests/one-offs/thinking/` that lists what a new game's start does: every effect the game's start script calls, with the DLC, date and game-rule conditions around it, and the dated history folders the game applies when it sets up a new game. A loaded save gets none of these. Nothing a player runs changes.

## [0.6.88] - 2026-11-24

### Added
- Measurement scripts under `tests/one-offs/thinking/`. They count which kinds of entries a fresh game has that a converted or updated save lacks, and which family titles each save holds. They also search the game's error logs for family titles, and find who the game tries to make a merchant family's head in a played save. Nothing a player runs changes.

## [0.6.87] - 2026-11-24

### Changed
- `ck3update lint` now checks a save against the game it will be loaded into, and says so in its first lines. That target is the version given with the new `--target` option, else the installed game's, else the save's own. Lint also always says which reference save it compared with and how it found it. Before, lint went by the version stamped in the save. An update for 1.21 stamps its save 1.20 on purpose, so lint warned on every such save checked against a 1.21 reference.
- A reference save found by default that is from another version than the target is set aside, and lint says what it used instead. A save older than the target gets one line saying the game converts it when it first loads it.

## [0.6.86] - 2026-11-24

### Fixed
- `ck3update lint` gave the wrong count for the titles a fresh game has empty that no game script names. It printed 1, then a line saying "1,720 titles". The count now says 1,720.

## [0.6.85] - 2026-11-24

### Fixed
- `ck3update soak` no longer clicks blind when the game's Exit dialog needs a real click. It first checks that the game's window is in front and that the spot under the cursor belongs to the game. If either check fails, it sends no click and says so in its notes. Before, a click meant for the game could land in whatever window you had switched to.

### Changed
- The game-window helpers (finding the window, sending keys, clicking, reading the log) now live in one place inside the package. The test harness imports them instead of keeping its own copy, so a fix lands once.

## [0.6.84] - 2026-11-24

### Changed
- The title check (`ck3update lint`) now sorts the titles a fresh game has and your save lacks into four groups, instead of counting almost all of them as one error:
  - **an error, each one named:** a title nobody holds in the fresh game, that the game's own scripts name. A script that names a missing title fails when it runs. Each title is listed with the files that name it;
  - **information:** the titles the game creates by itself when it loads your save, measured for each game version. For 1.21 that is its 290 new counties and baronies;
  - **information:** the titles nobody holds in a fresh game and no script names, counted;
  - **information, each one named:** the titles a ruler of the fresh game holds, which your campaign lacks because it doesn't have that ruler.

  On the founding campaign's 1.8 route, the error now names the 29 titles of 1.21's merchant families that the game's scripts name, where it counted 1,757 titles before. The game folder is needed to read the scripts. Without it, every missing title nobody holds is still counted as an error.

## [0.6.83] - 2026-11-23

### Added
- The settings file keeps channel settings for every run. Add `show = ["transplant:-1"]` under `[output]`, in the same form as `--show`, to turn a part of the output down or up without typing the flag each time. For each channel, `--show` wins over the `CK3SM_SHOW` environment variable, which wins over the file. A malformed setting stops the run with a plain message. The transplant's summary line now also counts the claims it wrote on both sides, so a player can turn that line down with the rest of the `transplant` channel.

## [0.6.82] - 2026-11-23

### Fixed
- When the update brings a person into your campaign from the reference save, and that person has a claim on one of your campaign's titles, the title now lists them as a claimant too. Before, the claim was written only on the person's side, which the game kept as it was. On the founding campaign's 1.8 save, 784 such claims are now written on both sides, as the game writes its own. The title check from 0.6.81 now finds none on that route. Saves already updated to 1.20 by an earlier version keep their one-sided claims.

## [0.6.81] - 2026-11-23

### Added
- The title check (`ck3update lint`) warns when a claim is written on one side only. A claim is stored twice, on the claimant and in the title's list of claimants, and a save the game writes keeps the two in step. On the founding campaign the check finds 437 claims (784 on the 1.8 route) held by characters this tool copied in from the reference, which the claimed titles do not list. The original 1.8 save has none.

## [0.6.80] - 2026-11-23

### Changed
- The rules page says what the game's 1.21 conversion does with the counties 1.21 adds. The game creates them at your first load (80 on the founding campaign). It does not always put them in the duchy a new 1.21 game has, and it can give a vassal's seat to such a county with no liege, so that vassal leaves your realm. The page used to say only that these counties are "left to the game".

## [0.6.79] - 2026-11-23

### Fixed
- The land check now sees land the game's own 1.21 conversion took. When you repair a save the game already converted (`--witness`), the check compares your witness save with the output, instead of the converted save you gave. The converted save had already lost the land, so before this fix the check reported no loss while some of your vassals' land was outside your realm. On the founding campaign's 1.20 save, it now names 16 realm titles held outside the realm after the repair, where it said none. The report says which save was compared (`before`). A witness of a different date than the save is not used, since its differences are play.

## [0.6.78] - 2026-11-23

### Changed
- The report and the save's record now name the `--custom-faith-as` answer `custom_faith_as`, after the option, instead of the older `wos_shape`. A record written by an earlier version still pre-fills the answer on your next update, and that update writes the new name. Anything that reads the report's JSON should read `custom_faith_as` (see `docs/reports.md`).

## [0.6.77] - 2026-11-23

### Changed
- An update is about half a minute faster. The step that works out who is whose vassal (used by the land check, the title check and the repair of missing vassal contracts) now reads each character in place instead of copying it first. It reads about twice as fast, and the saves it writes are byte-for-byte the same as before. On the founding campaign the full update went from 563 to 530 seconds.

## [0.6.76] - 2026-11-23

### Changed
- A county the current game puts in a different duchy your campaign already has now moves into that duchy, when you answer the `duchies` question with fix (the default). Before, such a county stayed where your campaign drew it. 1.21 itself redrew five counties this way (Canavese, Ingolstadt, Mantua, Parma and Tortona), so every 1.20 save has them, and the game's own conversion leaves them where they were. Saves made with older versions of this tool can have more. On the founding campaign's 1.20 save, 60 counties move, and afterwards none differs from a new 1.21 game's duchies. The report names each one, and says when the duchy it joins is held outside your realm. Answering "leave" changes nothing.

### Fixed
- Updating a save older than 1.20 straight to 1.21 could write a broken save. In 1.21's own step, the rule that adds 1.21's new duchies reused a plan made before the earlier step wrote, and could place its edits at the wrong positions. It had never run that far on such an update until this release gave it something to do. It now plans on the save it is given, and does nothing when the earlier step already did the work.

## [0.6.75] - 2026-11-23

### Added
- The land check. Every update report now has `land_check`, which compares the save you gave with the output. It lists any title someone in your realm held that someone outside your realm now holds; on the founding campaign there are none.
- The land check also names the baronies the update left in their old county. The current game moves each one to its own county when it first loads the save, and the barony goes to that county's holder. For each, the report says who holds it, who gets it, and whether it leaves your realm. A barony that is its holder's realm capital stays with him. On the founding campaign, 9 change hands and 2 stay, matching what the game did when it loaded the output. One goes to a ruler outside the realm. The output prints a summary line, and names each such title and barony.
- `ck3update lint <save> --before <output>` runs the same title check on a save the game wrote back. On the founding campaign's re-save it names the one barony the game gave to a ruler outside the realm. The exit code is unchanged.
- `--no-lint` now skips the land check too, along with the other checks on the output.

## [0.6.74] - 2026-11-23

### Changed
- On a 1.20 save, the step that adds the duchies 1.21 split out also moves some baronies to the county a fresh 1.21 game puts them in. Its report now names each one, as `b_x: c_old -> c_new`, under `baronies_moved`; before, the report listed only the new duchies and the counties moved into them. The save is unchanged. On the founding campaign's 1.20 save it names 33 baronies, the same 33 an independent before-and-after comparison finds.

## [0.6.73] - 2026-11-23

### Changed
- When the update adds a duchy the current game has and your campaign lacks, and you answer the duchies question with "fix" (the default), the duchy now goes to the ruler in your realm who held the old duchy its counties were in, provided he or his vassals held each of those counties. It joins his titles and answers to whoever his old duchy answered to. Before, every new duchy came in unheld. The report names each grant, and says when a king goes over the game's two-duchy limit; dukes have no such limit. Answering "leave" changes nothing. On the founding campaign six duchies go to their dukes (Sudovia's king goes over the limit), and six stay unheld. `docs/policies.md` lists the decision.

## [0.6.72] - 2026-11-23

### Changed
- Development tools only: the two measurement scripts the next checks rely on now read titles through the tool's own title reader instead of a copy of it. They count new duchies, redrawn borders and realm land, and find baronies that change hands. Their output is unchanged on the same saves; the earlier copies stay as the record of the runs they made.

## [0.6.71] - 2026-11-23

### Added
- `docs/policies.md` lists every decision where the tool takes a value either from your campaign or from the new version's own game, with the side each takes today and the questions you can answer either way. It shows one disagreement plainly: two counties take their rite from your campaign but their culture from the new game. Nothing changes what the tool does; the list makes the choices visible in one place.

### Changed
- `--auto all=mygame` and `--auto all=newgame` are now the two ends of one shared preference, which every question maps to its own answers. They behave exactly as before. The tool now names `dazzle-lib` as a dependency (it was already installed with `dazzle-filekit`).

## [0.6.70] - 2026-11-23

### Changed
- One reading now serves both places that look for vassal rulers without the contract the game expects: the rule that writes a missing contract, and the save check that reports one. The rule asks whether such a ruler has any contract at all; the check asks whether he has one with that very liege. Each keeps its own question. Updated saves and the save check's reports come out byte for byte as before. The rule now also reads a title's liege where the game writes it on the same line as the title's type, as 1.21 does for titles without a name. It found 23 such lieges in one converted save; the rule runs only on older saves, so its results there do not change.

## [0.6.69] - 2026-11-22

### Changed
- The rule for a person's culture is now written once: a living person keeps their own culture, or else takes their house head's, as the game does on load. The save check that names people whose culture cannot resolve uses it, and so do the 1.21 repair that writes those cultures and the new-map transplant. Each still looks for a house head where it did before. Updated saves come out byte for byte as before, with and without `--witness`, and the save check names the same people.

## [0.6.68] - 2026-11-22

### Changed
- `soak` keeps each of your autosaves once, in `autosave-guard-store` beside its run folders, instead of copying all of them into every run. Each run's `autosave-guard` folder now holds a `MANIFEST.json` naming each file, its checksum and its stored copy. Putting an autosave back reads the stored copy and checks its checksum before writing. It writes through a temporary file, checks that file too, and only then replaces your autosave, with its original timestamps. Repeated runs on the same autosaves no longer use most of a gigabyte each. `docs/soak.md` describes it.
- The hashing, the atomic writes and the lock come from `dazzle-filekit`, which now needs version 0.5.3 or later.

### Fixed
- `soak` finds the game's documents folder where Windows keeps it, including a Documents folder moved to OneDrive. Before, it assumed your user folder's `Documents`, which on a moved profile is not where the game's saves are. If it cannot find the folder, it stops before changing anything and asks for `--docs`.
- A soak that crashed no longer blocks the next one. Its lock is now one the operating system releases when the process ends; before, a leftover lock file refused every later soak until someone deleted it.

## [0.6.67] - 2026-11-22

### Changed
- Development tools only: the measurement scripts behind today's audit and design were added as they were run. They count title moves, baronies and claims between a campaign and a fresh game of the new version, and which story characters a migration would displace.

## [0.6.66] - 2026-11-22

### Changed
- The rules that carry 1.20 buildings into 1.21 districts come in pairs: one runs before the game converts the save, the other repairs a save the game already converted, from your last 1.20 save (`--witness`). Each pair (wonders R33 and R35, regular districts R41 and R42, duchy capitals R48 and R45) now shares one body, with the save the buildings are read from as its argument. A fix to one now reaches both. Updated saves come out byte for byte as before, with and without `--witness`.

## [0.6.65] - 2026-11-22

### Changed
- What a built-in rule cannot run without (a reference save, your last save from before 1.21, the old game's map) is now written once, in the rule's own `patch.toml` as `needs = [...]`. Before, it was kept in separate lists inside the tool. `docs/writing-a-patch.md` describes the field. An unknown word in it is refused when the pack is read. Updated saves come out byte for byte as before.

### Fixed
- `status` and `update` no longer hold back the rule that repairs people left without a culture (R51) when you give `--source-reference` without `--reference`. That rule reads each person's culture from either save. Before, the plan skipped it as "needs a reference save" and could report a converted save as already current. `ck3update rule R51` now says it takes either one.

## [0.6.64] - 2026-11-22

### Changed
- One lookup now answers "which rule is this?" for every command, by id or name, across the built-in rules and the 1.21 packs' rules. Naming a 1.21 pack's rule without a `-`, as in `--rules all,R51`, is now accepted, and it runs even when `disable` turned it off. Before, it was refused as an unknown rule. Updated saves come out byte for byte as before.

## [0.6.63] - 2026-11-22

### Changed
- Development only: the new-map transplant moves a campaign title to a new parent in one place. This covers baronies the new map puts in another county, titles whose old parent the map removed, and counties joining a new 1.21 duchy. Before, each of the three cases was coded separately in three places. Saves come out byte for byte as before; this was checked on two campaigns.

## [0.6.62] - 2026-11-22

### Changed
- A save file that lacks the titles or the characters section is refused when the new-map transplant runs, with a message naming the missing section. Before, it read as a save with no titles and failed later, less clearly. Whole saves are unaffected and come out byte for byte as before; this was checked on two campaigns.

## [0.6.61] - 2026-11-22

### Changed
- Development only: the new-map transplant reads each title's holder and de jure and de facto lieges through one shared reader instead of thirteen copies of the same lookup. Saves come out byte for byte as before; this was checked on two campaigns.

## [0.6.60] - 2026-11-22

### Changed
- Development only: the ten slow tests, which read real saves or build a large one, are marked `slow`. `pytest -m "not slow"` runs the rest, over 1,750 tests, in about a minute. Plain `pytest` is still the full suite, and the pre-push hook runs it. A test that takes over 10 seconds without the mark now fails, naming itself, so the fast set stays fast. `python tests/which_slow.py` says which slow tests directly cover a change.

## [0.6.59] - 2026-11-22

### Fixed
- The rules of the later built-in packs can be left out like any other rule. `--rules -R50` with `update` leaves out 1.21's new duchies, and `status` shows the rule as "left out by --rules". Before, the tool refused the id as unknown, though the rules page said it worked. `ck3update disable R51` now turns such a rule off for every later run, and `disabled` lists it by name. `migrate` and `check`, which never run these packs, accept the id and change nothing.

## [0.6.58] - 2026-11-22

### Fixed
- Updating a save to 1.21, each culture keeps its progress in the Development innovations, which 1.21 renamed to Prosperity. The game's own conversion dropped the old names, so a carried culture lost that progress and any fascination with one of them. A new rule in the `to_1_21` pack, R53, renames them before the game converts the save. On the founding campaign, the first Prosperity innovation is now done in 190 cultures and part-way in 67, where the game alone left none. A culture that already lists the Prosperity innovation keeps it as it is.

## [0.6.57] - 2026-11-21

### Changed
- Development tools only: the script that runs the game for tests closes the debug console with a real key press after typing a command. Before, the console often stayed open, and the normal close's Escape only closed the console. It also tries harder to bring the game window in front before any key or click, and still sends nothing until the game is in front.

## [0.6.56] - 2026-11-21

### Fixed
- R51, with `--source-reference`, now also repairs the people an earlier update brought in who joined a house whose head has another culture. They logged no error, but the game gave them that head's culture instead of their own. On the founding campaign: 11 people. A person whose head is the same person in both saves is left alone, since that head may have changed culture in play.

### Changed
- Development tools only: a script that puts the player's autosaves back from a run's backup, for a game left open after a test run.

## [0.6.55] - 2026-11-21

### Fixed
- Updating a 1.8 save, the people brought in from the new game's map keep their culture. The game saves a person's culture only when it differs from the head of their house, and reads it back from that head. Some of these people joined a house of yours that had no head. The game then had no culture for them, and logged an error for each one every month. On the founding campaign: 82 people, about 3,000 errors a game year.
- A save already updated to 1.21 can be repaired with two new rules in the `repair_1_21` pack. R51 writes the culture of each such person, read from a reference save. Give `--source-reference` with the 1.20 reference your earlier update used, and every one is found. R52 gives a county the game left without a culture the culture a new 1.21 game gives it. On the founding campaign: Sobrarbe and Huesca, which a game update added before 987 with no culture, are now Basque.

### Added
- The save check now names a person with no culture of their own whose house has no head (an error), and a house with living members but no head (a warning).

### Changed
- Development tools only: the script that runs the game for tests waits longer after a console save or script, so its close is not swallowed by the console.

## [0.6.54] - 2026-11-21

### Changed
- Development tools only: the script that runs the game for tests can now press keys for real (`--h-real-keys`), with the game window in front. Before, it sent them as messages, and the game sometimes ignored them: one test run never unpaused and played two days, not four years. Measurement scripts for the culture errors carried saves log in play were added.

## [0.6.53] - 2026-11-21

### Changed
- Development tools only: the script that runs the game for tests can now close it normally with real input: Escape, then Exit Game, then Exit to Desktop, each sent only with the game window in front. Before, every close it tried was ignored by the game, and a person had to close it.

## [0.6.52] - 2026-11-21

### Fixed
- Updating a 1.20 save for 1.21, the duchies 1.21 added now exist. The game's own conversion never creates a duchy your save lacks, so Artois, Liège, Passau, Upper Lombardy and seven more were missing from a converted campaign, and had no market. The update now adds each such duchy that has counties in your save, unheld as in a new game, and moves those counties into it, before the game converts the save. On the founding campaign: 11 duchies, 23 counties. The `duchies` question leaves them out (`l`, or `--auto all=newgame`).

## [0.6.51] - 2026-11-20

### Fixed
- Updating a 1.8 save to 1.20, the duchies a newer game added now get their counties. The update already wrote these duchies, but left their counties in the old duchies, so they were empty titles, and in 1.21 an empty duchy has no market. Each such county now moves into the duchy a new game puts it in. Nobody is given the new duchy: it is unheld, as in a new game. A county whose new-game duchy your campaign already had stays where your campaign put it. On the founding campaign this moves 54 counties into 27 duchies; 9 of them had none.

### Added
- A second question, `duchies`. Answer `l` (or use `--auto all=newgame`) to leave the counties where your campaign had them, as the game itself would; `f`, the default, moves them.

## [0.6.50] - 2026-11-20

### Changed
- Development tools only: the script that runs the game for tests no longer force-closes the game when its normal close fails. It waits, and asks the person to close it. Two measurement scripts were added, one comparing saves before and after play, one tracing missing markets. A hand-run test checklist for 0.6.49's innovations repair (`tests/checklists/`).

## [0.6.49] - 2026-11-20

### Added
- A save going to 1.20 now lists every innovation a new 1.20 game lists on every culture. A 1.8 save lists only 1.8's innovations, and the game's first load never adds Pole Vault or Legacy of Persia's fritware and mural sextant, so those cultures could never research them. The update adds each missing innovation before that load. It spreads only innovations a new game gives every culture, so one meant for some cultures only is never spread. An added innovation starts discovered only where a new game's version of the same culture starts with it and the culture has reached its era. On the founding campaign it adds 21 innovations over 229 cultures.

### Changed
- The innovations repair for 1.21 also spreads only innovations a new game gives every culture. A new 1.21 game gives all of them to every culture, so the repair's result doesn't change.

## [0.6.48] - 2026-11-20

### Fixed
- The innovations repair for 1.21 now also adds the two Legacy of Persia innovations, fritware and the mural sextant. Their names carry a DLC prefix, and the repair didn't recognize them, so converted cultures still couldn't research them. On the founding campaign the repair now adds 27 innovations (6,302 entries), not 25.

### Changed
- The glossary explains the words the guides use: the game and save folders, playset, witness, the same-date rule, phase one and phase two, the save names used when comparing routes, 1.21's districts, settlement size and prosperity, the update's questions, and game words such as rite and men-at-arms.
- The guide no longer says a 1.20 save is refused in a 1.21 game; it hasn't been since 0.6.11. The page on what the updater adds for a 1.8 save now says that both routes still leave three innovations added after 1.8 off most cultures on 1.20.

## [0.6.47] - 2026-11-20

### Added
- Three pages on what the updater adds beyond the game itself, linked from the docs index. [For a 1.8 save](docs/what-the-tool-adds-1.8-to-1.20.md) compares the game alone, stepping through 1.18 and 1.19, with the updater on the same campaign. [After 1.21's own conversion](docs/what-the-tool-adds-1.20-to-1.21.md) lists what the game's conversion of a 1.20 save keeps, gets wrong and loses. [What changed in 1.21, and why](docs/what-changed-in-1.21-and-why.md) explains the new economy, setting what Paradox said beside what the game's files show, and what to open first in a carried campaign. Every claim rests on a measurement of this project's founding campaign.
- The README now says up front that the updater works with Silk & Silver (1.21), still in beta. Its quick start gains the step 1.21 needs after the first load: save at once, then run `update` on that save with `--witness` and your last 1.20 save. Its test record covers 1.21, and the buildings 1.21 has no place for yet are listed under what is not handled.

## [0.6.46] - 2026-11-20

### Fixed
- A 1.20 save brought to 1.21 now gets its duchy-capital buildings before its first load, as 0.6.43 meant it to. The patches that run first write the save's wonders and regular districts, and after them the duchy-capital patch no longer read each holding's own buildings. It then found no castle, and every duchy-capital building failed the castle level it needs. On the founding campaign's 1.8 save it wrote none of 9; it now writes 7, as from its 1.20 save.

## [0.6.45] - 2026-11-20

### Added
- `lint` now also checks each province's resource district and duchy-capital district: whether the game allows the district there, and whether each building in it is legal. Before, it read only the regular districts.

### Changed
- [What is not carried over](docs/not-carried-over.md) has a section on 1.21's districts: buildings with no chosen successor, a county without the trade good, walls outside a county capital, full holdings, tribal holdings, the Great Wall's upper tiers, tax assessors, resource districts above tier 2, and the resource slot the game already filled.

## [0.6.44] - 2026-11-20

### Added
- Quarries, logging camps, orchards and elephant pens are now carried into 1.21, where they became resource districts (stone, forestry, fruit, ivory). The game's conversion wrote none of them. A province has one resource slot, and the update writes the district only where the county has the trade good. An empty slot gets the district at your old tier, but at most tier 2, since higher tiers need innovations no converted culture has. A slot that already holds the same district is raised to your tier.
- A slot that holds a different district asks the first of the update's questions, `resources`. The default, `m`, keeps the game's district and adds the small building of your old kind inside it. `k` keeps it and adds nothing. `r` replaces it with yours, and is offered only when the game's district holds nothing but its own building. `--auto resources=k` (or `all`, `all=mygame`, `all=newgame`) answers in advance. On the founding campaign with the default: 426 districts written, 21 raised, 161 small buildings added, none replaced.

## [0.6.43] - 2026-11-20

### Added
- Duchy-capital buildings (march, jousting lists, blacksmiths, royal forest and the others 1.21 kept) are now carried into 1.21. The game's conversion dropped every one. The update writes each into a 1.21 duchy-capital district, but only where the game would allow that district: the barony is the duchy's capital barony, and the county's ruler holds the duchy. Under a republic the game asks something else, so such a province is listed in the report instead of written. A save you already loaded in 1.21 gets them from your last 1.20 save, given with `--witness`. A 1.20 save gets them before its first load in 1.21. On the founding campaign both ways write the same 7, and list the two tax assessors, which no 1.21 duchy-capital district takes.

## [0.6.42] - 2026-11-20

### Added
- A save the game converted to 1.21 can now research the innovations new in 1.21. In a fresh 1.21 game every culture lists every innovation, and a culture can only research what it lists. The game's conversion never added the new ones (prospecting, coppicing, heavy plow, monasticism and others), so no converted culture could ever research them. The update now adds each missing innovation to each culture. One starts discovered only where a fresh 1.21 game's version of the same culture starts with it and the culture has reached its era. Otherwise it starts undiscovered. This needs a 1.21 reference save. `--rules -R47` leaves it out.

## [0.6.41] - 2026-11-20

### Added
- The update's plan now says, before anything runs, how each question the update will ask is going to be answered. The answer can come from `--auto`, or be asked for each province at the terminal. Otherwise it is the question's default, and the line says why no one will be asked. A question appears only when the patch that asks it will run.

## [0.6.40] - 2026-11-20

### Added
- `update --auto` answers the update's questions in advance, so a run never has to stop and ask. `--auto all` takes each question's default. `--auto all=mygame` prefers what your save had, and `--auto all=newgame` prefers what the new game version set up. A single question can be answered on its own, as `--auto resources=m`. Later entries win, so `--auto all=newgame,resources=m` mixes the two. At a terminal, a question nobody answered in advance is asked, and an answer like `am` settles every remaining question of that kind. The report lists each answer and how it was reached. The first question that uses this comes with the resource-district carry.

## [0.6.39] - 2026-11-19

### Changed
- The check that decides where a 1.21 building may stand now reads more of the game's own rules: the holding level and innovation a building needs, the ruler's government, and whether the county's ruler also holds its duchy. Before, it set aside any building behind those rules, so duchy-capital buildings, higher resource tiers and the small resource buildings could never be carried. What the update already carries is unchanged.

## [0.6.38] - 2026-11-19

### Fixed
- Python 3.10 works again. Since 0.6.34 the 1.21 building carry loaded its table with a module that only exists from Python 3.11, so `update` on a 1.21 save stopped with an import error on 3.10. The same problem stopped the 3.10 test run in CI. A new test keeps every module on the shared TOML reader.

## [0.6.37] - 2026-11-19

### Changed
- An uncompressed save can now be updated and edited. Before, only `inspect` and `lint` read one. The game writes saves uncompressed when you save from the console with debug mode on. The new copy is written compressed, as the game normally writes it.

## [0.6.36] - 2026-11-19

### Added
- When a save older than 1.20 is brought to 1.21 with a reference save, the provinces filled in from the reference now keep the districts a fresh 1.21 game gives them. Before, they arrived empty.

## [0.6.35] - 2026-11-19

### Added
- `update` on a 1.20 save now writes your regular buildings into 1.21's districts before you first load it, by the same rules as `update --witness`. The game keeps them when it converts the save.

### Fixed
- The district check read county capitals wrongly from a 1.20 save, and could count a duchy capital as a county capital. It now uses 1.21's own county capitals where they matter.

## [0.6.34] - 2026-11-19

### Added
- `update --witness` brings back more of what the game's 1.21 conversion drops. Each holding's main building returns to the tier your last 1.20 save had. The conversion had put every one back to tier 1.
- Your buildings return to the regular districts the conversion left empty, where 1.21's rules allow them. Walls go only in a county capital, each building's tier fits its district's level, and a building that needs a trade good is placed only where the county has it.
- Every building that can't be placed yet is named in the report, with the reason. Many old buildings have no decided 1.21 successor yet, and stay listed until one is chosen.
- A check that a save's districts follow 1.21's rules. Tested against a fresh 1.21 game and an updated campaign.

## [0.6.33] - 2026-11-18

### Changed
- The tests now check the tool's reasoning about saves against more of what the game actually writes. Every reader of title names and title files is tested against every form the game uses, including 1.21's layout and names with an apostrophe. The reshaping of entries copied from a 1.21 game, and the repairs to a save the game converted, are tested on the real 1.21 shapes. The tool's behaviour is unchanged.
- Measurement scripts under `tests/one-offs/thinking/` show what the game's own 1.21 conversion keeps of a save's buildings, and how closely an update made with only the current game matches one made with the previous version.
- The roadmap is refreshed: it is now the plan itself, mirrored by the pinned first issue. 0.4.x and 0.5.x are listed as done, and 0.6.x, patch day for the trade update, is next. The README's reference-save steps are clearer about when to save.

## [0.6.32] - 2026-11-18

### Fixed
- The wonders written into a 1.21 save now get building and district numbers the game isn't already using. Before, a save whose buildings had been rebuilt in 1.21 could get a new wonder on a number already taken, and the game would drop it. A save the game has only just converted wasn't affected.

## [0.6.31] - 2026-11-18

### Changed
- The fields 1.21 added to titles, provinces and domiciles are now read from the two field baselines that ship with the tool, not from lists written by hand. The result is the same. A later game version's changes can then come from a new baseline.

## [0.6.30] - 2026-11-18

### Changed
- `update --witness` reads the reference save and the witness save once each. Before, the 1.21 repairs read them up to three and five times, and each read decompresses a save of about 200 MB.

## [0.6.29] - 2026-11-18

### Fixed
- When a 1.8 save takes entries from a 1.21 reference, a built duchy-capital wonder in a copied province, such as the Theodosian Walls, now comes through. Before, it was dropped while the entry was reshaped for 1.20.

## [0.6.28] - 2026-11-18

### Fixed
- Every barony's province is now found in the game's title files. 14 baronies in 1.21's files (Asmat, Bintuni, Dolok, Kaimana and others) were missed before, because the reader expected nothing to come before a barony's province.

## [0.6.27] - 2026-11-18

### Fixed
- Titles whose names contain an apostrophe, such as 1.21's `b_ka'abir` and `b_mansa'l-kharaz`, are now read whole. Before, the barony repair read them cut short at the apostrophe and silently skipped them.

## [0.6.26] - 2026-11-18

### Added
- A docs page, [Old game files](docs/old-game-files.md). It explains what the tool carries from older versions (about 0.9 MB of maps, face genes and counts), when an older build's files still help, and how to get them, through Steam's Betas tab or DepotDownloader.
- `scripts/verify_depot_download.py` checks a DepotDownloader download against its manifest: every file present, the right size, the right SHA-1.

## [0.6.25] - 2026-11-18

### Added
- `update` now takes a save older than 1.20 into a 1.21 game in one plan. Before, it refused. The save goes through the 1.20 step, still stamped 1.20, then the 1.21 preparation. You load it once in 1.21 and save, then run `update` on that save with `--witness` to repair what the game's conversion dropped. `status` names this route.
- A save already on 1.20 takes only the 1.21 step, as before.
- Tested on a 1.8.1 campaign in 1.21: it loaded with no duplicate titles, every character counted, and phase two matched the result of the 1.20 route.

## [0.6.24] - 2026-11-18

### Added
- A save older than 1.20 can now be brought forward with a reference save made in 1.21, the only kind a player can still make. Entries copied from that reference are reshaped into the 1.20 layout the output keeps, so the game converts them on its first load like everything else.
  - Fields only 1.21 has are removed.
  - Each county gets back the development that 1.21 calls prosperity; the game's own conversion maps them one to one.
  - Each holding gets a 1.20 list of building slots. The slot counts come from a small table shipped with the tool, so no older game is needed.
- 1.21's merchant-family titles, and noble families that already have a ruler, are left out for now. They are new to old campaigns and wait on a decision.
- Faces are unaffected: checked on 36,700 characters.

## [0.6.23] - 2026-11-18

### Fixed
- Saves and reference saves written by 1.21 are now read correctly. 1.21 puts a title's name on the same line as its type, and the tool expected it on a line of its own. With a 1.21 reference, the tool read almost none of the reference's titles. It then copied the whole map in as new titles, leaving every title twice, and the game crashed on load. This was the cause of the crash when bringing a 1.8 save forward with a 1.21 reference.
- The check that every title name is unique now sees 1.21 titles too. It had missed those duplicates for the same reason.

### Added
- The tool refuses a reference save whose titles it cannot match to the campaign's, instead of copying them in. It names how many it could read and match.

### Changed
- The check that every held county has a county record no longer counts 1.21's family titles (noble and merchant families), which are not land.

## [0.6.22] - 2026-11-18

### Fixed
- Restores the province sizes the game loses when it converts a save to 1.21. 1.21 gives each province a size that decides which buildings it can have. When converting, the game sets every province to the smallest size, even great cities like Rome and Constantinople.
- `update` now raises each province to the size a new 1.21 game gives it on the same date, and never lowers one. It needs a 1.21 reference save. Tested in 1.21: 547 provinces raised, and all kept their size through the game's next save.

## [0.6.21] - 2026-11-18

### Changed
- Corrected the explanation of the cooldown clean-up in 0.6.20 below. Those cooldowns belong to old decisions the game replaced with activities long before 1.21. 1.21 did not remove them. What the tool does is unchanged.

## [0.6.20] - 2026-11-18

### Fixed
- Clears another fault the game leaves when it converts a save to 1.21. An old save can still hold cooldowns for decisions the game replaced with activities long ago, such as going on pilgrimage or a hunt. 1.20 ignored them. When converting, 1.21 drops their names and then logs an error for each on every load.
- These nameless cooldowns are dropped, since their decisions no longer exist. Cooldowns that still name a decision are kept, including those of mods not active at the time. Tested in 1.21: 2,187 dropped, and the error log lost exactly 2,187 lines. This runs together with the title-type repair, when a 1.21 reference save is given.

## [0.6.19] - 2026-11-18

### Fixed
- Repairs a fault the game itself leaves in a converted 1.21 save. Converting an old save, the game leaves some titles' type blank, then cannot read it on every later load. This hits Japanese noble families, landless adventurers, cardinals, ecclesiastical titles and older mercenary companies.
- `update` now fills each blank type from what decides it in a new 1.21 game. It needs a 1.21 reference save, but not `--witness`. Tested in 1.21: 1,974 titles fixed and kept, and the game's error log lost exactly 1,974 lines. Titles no rule decides keep their blank type and are reported.

## [0.6.18] - 2026-11-18

### Changed
- The barony repair also covers holders who kept some of their land. Each one gets the lost barony back alongside the land they still hold. Tested in 1.21: 15 of 20 stayed through the game's next save. Together with the landless holders, 75 of 83 baronies came back.
- To keep the game's own choice of holders instead, leave the repair out with `--rules -R37`.

## [0.6.17] - 2026-11-18

### Added
- `update --witness` now also gives back baronies the game's 1.21 conversion took away. 1.21 moved some baronies into a different county. When the game converts an old save, it gives each of those baronies to the new county's ruler, and the old holder ends up landless. The repair gives each barony back to the character who held it in your last save from before 1.21. They become a vassal of the new county's ruler and keep their government.
- Tested in 1.21 on a real campaign: 60 of 63 baronies came back and stayed through the game's next save. The game gave the other 3 to someone else. A holder who still has other land, and a barony 1.21 removed, are reported rather than changed.

## [0.6.16] - 2026-11-18

### Changed
- `status` on an up-to-date save now says "no patch runs on it" instead of "no pack is selected for it". The old wording was wrong once the 1.21 repair pack was selected.
- When a 1.21 save could be repaired, `status` adds that `--witness <your last save from before>` would repair it.

## [0.6.15] - 2026-11-18

### Added
- `update --witness <your last save from before 1.21>` repairs a save the game already converted to 1.21. It writes back the wonders the game's conversion dropped, read from the old save, and adds 1.21's roads from a reference save. Tested in 1.21: all 134 wonders and 4,201 roads came through.
- The old save must have the same in-game date as the 1.21 one, which is what you get if you loaded it and saved straight away. If you played on, nothing is written, so your play is never overwritten.

## [0.6.14] - 2026-11-18

### Added
- The save game's record now keeps each update's in-game date.
- `status` uses it to recognise a save prepared for 1.21. It says to load the save once in 1.21 and save it.
- `status` also recognises a 1.21 re-save from the same date, which the later repairs will apply to.
- A 1.21 save from a later date was played on since. `status` says those repairs will not run on it, so they never overwrite your play.

## [0.6.13] - 2026-11-18

### Added
- Groundwork for players who already loaded their old save in 1.21 and lost their wonders. The tool can now read the wonders from your last 1.20 save and write them into the 1.21 one. Tested in the game: all 134 wonders and 4,201 roads came through the next save. `update` does not offer this yet.

## [0.6.12] - 2026-11-18

### Fixed
- `lint`'s summary said "family(ies) 1.20 will log". It now says "the game will log". The check judges against the game you have installed, which is 1.21 now, so the old wording misled.

## [0.6.11] - 2026-11-17

### Added
- `update` now prepares a 1.20 save for 1.21 (Silk & Silver). It writes your wonders, great works and duchy-capital buildings as the districts 1.21 uses, and adds 1.21's roads from a 1.21 reference save. The save stays a 1.20 save. Load it once in 1.21 and save, and the game finishes the conversion while keeping what the tool wrote. Tested in 1.21: 133 of 134 wonders and all 4,201 roads came through. The plan says this in its notes.
- Your other buildings (farms, walls and so on) are not carried yet. The game keeps only each holding's main building, so a converted holding earns much less until that work lands.

### Changed
- A 1.20 save in a 1.21 game is no longer refused. The built-in `to_1_21` pack covers it.

## [0.6.10] - 2026-11-17

### Added
- Groundwork for carrying wonders into 1.21. When the game converts an old save, it drops every wonder, great wall and duchy-capital building. The tool can now write each built one into the save as the 1.21 district the game uses for it, before the game converts the rest. A wonder with no matching district in 1.21 is reported by name and never guessed. In our test save, 134 of 164 carry over. 10 have no district in 1.21, and 20 are great-wall tiers that 1.21's district does not take. `update` does not use it yet.

## [0.6.9] - 2026-11-17

### Added
- Groundwork for carrying buildings into 1.21. The tool can now read from the game's own files where a 1.21 building may stand: which holding's districts host it, which resource or wonder district it belongs to, and when the game decides by a condition of its own. It also finds the 1.21 district for a wonder (157 of the 188 in our test save, by name). `update` does not use it yet: it is for the building carry still to come.

## [0.6.8] - 2026-11-17

### Added
- Each folder inside the package has a README: what it holds, why it exists, who reads it, how it ships, and anything about its design that may want tidying later. The folders are `packs`, `patches`, `rules`, `baselines`, `known_genes`, `known_titles` and `_vendor`.

## [0.6.7] - 2026-11-17

### Fixed
- `reference-mod` also copies the game's button picture for the bookmark list on the left of the bookmark screen. The list draws each bookmark from that picture, and ours had none.

## [0.6.6] - 2026-11-17

### Fixed
- `lint` no longer compares a save with a reference from another game version without saying so. A reference found by default that is from another version is set aside, and the field check uses the record shipped for the save's own version. Before, a 1.21 save checked against the 1.20 reference reported 17,680 "missing" titles that a 1.21 game does not miss. A reference you name with `--reference` is still used, with a warning.

## [0.6.5] - 2026-11-17

### Added
- Groundwork for 1.21 roads. When the game converts an old save to 1.21, the save gets no roads, while a new 1.21 game has about 4,200. The tool can now copy them from a 1.21 reference save into a converted one. `update` does not use it yet: that comes once it is settled who converts a save to 1.21.

## [0.6.4] - 2026-11-17

### Added
- `scripts/conversion_scorecard.py` scores a save against the game's own re-save of it in a new version. Each database is marked kept, re-encoded, dropped or built new, and a last line sums it up. It shows what the game's own conversion keeps and what it loses, so a patch knows where to start. The gamediff guide explains it, with a control to run first.

## [0.6.3] - 2026-11-17

### Fixed
- The reference bookmark's tab at the top of the bookmark screen now has the game's stone frame, like the 867, 1066 and 1178 tabs. It reads "Ref 987" for a 987 start. Before, the tab had no background, because the bookmark belonged to no group.

## [0.6.2] - 2026-11-17

### Added
- `reference-mod --force` replaces a reference mod it wrote earlier for the same date. You no longer need to move the old one aside after a game update. Its files are written over, and nothing is deleted. The tool knows its own mods by their name, which always ends in "(ck3update)". If the mod there has another name, it asks before writing over it, and the default is no. Without a terminal to ask from, it refuses and says why.

## [0.6.1] - 2026-11-17

### Added
- The tool now knows the shape of a 1.21 save. Its record of the fields a 1.21.0 save holds ships with it. The check after an update uses that record for a save written by 1.21.0.
- A second built-in pack, `to_1_21`, is listed in every plan. It is for saves from 1.20 going to 1.21. It carries nothing yet, and the plan says so.

### Changed
- `status` and `update` on a 1.20 save in a 1.21 game now explain the refusal. They name the 1.21 pack, say it carries nothing yet, and say that loading the save in the game converts it the game's own way.

## [0.6.0] - 2026-11-17

The start of the 0.6 line: Crusader Kings III 1.21 "Florin" (Silk & Silver).

### Changed
- `reference-mod` writes a bookmark mod for the game you have installed. The mod's supported version is the installed one (`1.21.*` today), so the launcher no longer marks it out of date, and its description names that version. The names are shorter, so the date fits on the bookmark's tab: the mod is "Ref Bookmark 987.10.27 (ck3update)" and the bookmark "Ref 987.10.27".
- The bookmark screen is no longer white. `reference-mod` copies the game's own British Isles bookmark picture and a location picture from your installation into the mod. Nothing is drawn or shipped with the tool. Without the game's folder the bookmark stays plain, and the command says so. The character still shows as a silhouette for now.

## [0.5.39] - 2026-11-17

### Changed
- The README and guides describe 0.5.34 to 0.5.38. The README says how the check after an update treats a field nothing decides, and that `reference-mod` takes the names the game shows. The rules reference and "Differences from the game" say that a carried custom faith gets the doctrine groups 1.20 added. They also say that a carried culture gets its head determination. The editing guide says an uncompressed save can be read but not edited.

## [0.5.38] - 2026-11-17

### Fixed
- `update`, `migrate` and `edit` now refuse an uncompressed save at once. The tool reads such a save but never writes one. Before, the refusal came only at the very end, after a couple of minutes of planning and rules.

### Added
- A hand-run checklist for 0.5.34 to 0.5.37, `tests/checklists/v0.5.38__Feature__after-goal-pass.md`. It walks through an uncompressed save, a custom faith's filled doctrines, carried cultures, lint's reasons and `reference-mod` by name, on a copy of an old save and in the game itself.

## [0.5.37] - 2026-11-17

### Added
- `reference-mod` now takes the names the game shows for the ruler's culture, faith, house and title, as well as game keys. `--culture Irish` is the culture `irish`, and `--title Ireland` is `k_ireland`. Case and accents don't matter. A house is found by its name alone or with its prefix. The faith is a rite, as 1.20's history files name it, so Catholicism's is "Roman Rite". A name that several keys share is refused, and the tool lists them. A name it does not know is refused with the nearest ones it does know. Names need the game folder, and keys work without it as before.

## [0.5.36] - 2026-11-17

### Added
- A new update rule, R32, gives each culture carried from an older save its head determination. 1.20 marks every culture as passing its headship by herd or by domain, and a 1.8 save has neither. The game does not fill it in on load. Every culture in the game's own 1.20 saves carries exactly the value its definition in the game files declares, so a carried culture takes the value its template declares. On the founding campaign that is 189 cultures. A culture made in play has no template, so it stays without one, and lint says so.

### Changed
- Lint now says why it leaves some fields unfilled. An artifact's type, wealth, quality and modifiers follow from nothing else in the game's own saves, so the update leaves them unknown rather than guess. Lint still warns about them and names the measurement. A culture's template stays unknown for cultures made in play.
- Lint no longer warns about four shapes the game writes itself. These are coats of arms with no emblem, a few unheld baronies with no coat of arms, tax slots with no collector appointed, and a dead character still filed among the living with an old domain. Each was found the same way in the original save and in the game's own re-save of the update. Lint lists them as information, with that measurement.

## [0.5.35] - 2026-11-17

### Fixed
- A custom faith carried from an older game version now gets the doctrines added since. Way of Scarcity, made in 1.8, had nothing in six doctrine groups 1.20 added, such as pilgrimage, funerals and monasticism. The game read each empty group as its first option, so pilgrimage showed as "Forbidden". The update now fills each such group from the faith it came from. If that faith has none, it uses the religion's own default. On the founding campaign, Way of Scarcity gets its origin faith's choices, including pilgrimage encouraged. The update's report names each group it filled and where the choice came from. Groups that belong to other religions stay empty, as the game's own faiths leave them.

## [0.5.34] - 2026-11-17

### Added
- A save the game wrote with compression turned off can now be read. Lint, the census and inspect take it. The tool still writes only the normal compressed save, and refuses to write this kind. The game's own re-save of an updated campaign is one of these, and reading it confirmed which fields the game fills in by itself on load (ethnicity, nomad name types, a faith's religious head, a mercenary company's county). The game fills in none of the other fields lint still reports, so those stay for the tool to settle.

## [0.5.33] - 2026-11-17

### Changed
- The editing guide (`docs/editing-a-save.md`) and the README show the edits with the names the game shows: characters ("Gabran Aelfweard"), holy sites separated by commas ("Bodh Gaya, Jerusalem, Iona"), rites ("Shafi'i") and doctrines with their group ("Pilgrimage Attitude: Encouraged"). The guide says how names work for every edit that takes a character.
- A hand-run checklist for typing names, `tests/checklists/v0.5.33__Feature__multi-word-names.md`, runs it on a copy of a real save with the real game.

## [0.5.32] - 2026-11-17

### Changed
- The edits now take names the way the game shows them.
  - **Characters.** A save stores a character's first name, house and titles as the game's internal keys; Gabrán is stored as `GabrA_n`. Typing "Gabran" or "Gabrán" now finds him, with or without the accents. With the game folder found, a query can also narrow by the names on screen, such as a house like "Uí Néill" or a mother like "Ælfweard" (typed "Aelfweard" works too). Lists of candidates print the names the game shows.
  - **set-eminent-holy-sites.** It takes names separated by commas, such as `"Bodh Gaya, Jerusalem, Iona"`. When two sites share a name, the faith's own holy sites settle which one is meant.
  - **set-faith.** A rite can be named as the game shows it ("Shafi'i", "Ásatrú"), and the report shows that name.
  - **set-doctrines.** It takes the names the game shows, with `+` and `-`, as in `"-Jewish Syncretism, +Christian Syncretism"`. A doctrine is named with its group, as in `"+Pilgrimage Attitude: Encouraged"`. A name several doctrines share is refused, with each listed. The game's keys keep working everywhere.
- Accents are taken off letters such as Æ, Ł, Ø and Þ as well, so "Aelfweard" matches "Ælfweard" and "Swietopelk" matches "Świętopełk".

## [0.5.31] - 2026-11-17

### Added
- Lookups now know the names the game shows, read from its own language files. A holy site can be found as "Ise Jingū" or "Ise Jingu", a rite as "Ásatrú" or "asatru", and a tenet as "Christian Syncretism". A doctrine is found by its group and name, as in "Pilgrimage Attitude: Encouraged". Some names are shared: "Encouraged" fits doctrines in two groups, and "Carthage" names two holy sites. A shared name is refused with each match listed, so you can pick one. Without the game folder, the game's keys still work, and a name that fails says the game folder is needed. Accents never have to be typed, even for names a save holds itself. The edits take these up in the next version.

## [0.5.30] - 2026-11-17

### Added
- Groundwork for typing names the way the game shows them. A shared reader takes the lists you type. Commas separate the items, so `"Bodh Gaya, Jerusalem, Iona"` reads as three names. Without commas each word is one item. A `+` or `-` in front of an item means add or remove, and also marks where the next item starts. A name may carry its group in front of it, as in `Pilgrimage Attitude: Encouraged`. Accents and punctuation are ignored when names are compared. Nothing a player runs changes yet; the edits take it up in a later version.

## [0.5.29] - 2026-11-17

### Fixed
- A report no longer crashes when it holds a name the console cannot show and the output is piped or redirected. One example is a custom faith named "Shintō Way" with `> report.txt` on Windows. Before, the command stopped with `'charmap' codec can't encode character`. Now the name is written without its accents, as "Shinto Way", and a character with no plain form becomes `?`. An interactive console shows the name as before.

## [0.5.28] - 2026-11-16

### Added
- The editing guide (`docs/editing-a-save.md`) has a new section, "Faith". It covers `set-faith`, `set-eminent-holy-sites` and `set-doctrines`, with an example of each, what each refuses, and the rules `set-doctrines` checks. The README's edit table has a row for each.
- A hand-run checklist for the three faith edits, `tests/checklists/v0.5.28__Feature__faith-edits.md`. It runs them on a copy of a real save and checks the results in the game.

## [0.5.27] - 2026-11-16

### Added
- A new edit, `set-doctrines`, changes a faith's tenets and doctrines, as a reformation in play would. Write `+key` to add one and `-key` to remove one, by the game's keys. For example, `ck3update edit <save> set-doctrines "Way of Scarcity" "+doctrine_pilgrimage_encouraged"`. A doctrine you add replaces the one the faith holds in the same group, or fills the group if it holds none. To swap a tenet, remove one and add another in the same call. The faith and its main rite change together.
- The rules come from the game's own files, so they follow the installed version. A faith holds three tenets. It may hold only one syncretism tenet. A tenet closed to its religion cannot be chosen, as Christian Syncretism is for a Christian faith. A doctrine every faith of its religion carries cannot be dropped, such as Teachings of Jesus. Each refusal names the file and line of the rule. `--dangerous` writes the change anyway and the report lists what was forced. The game folder is found through Steam or `CK3_GAME_DIR`.

## [0.5.26] - 2026-11-16

### Added
- A new edit, `set-faith`, changes the faith a character follows, as a conversion in play would. Name a rite to choose it exactly: `ck3update edit <save> set-faith 16838491 shafii`. A rite's spelling does not matter (`Shafi'i` works), and its number works too. Name a faith instead, such as `sunni`, and the character gets that faith's main rite. The report names the old and new rite and faith. When the faith changes, it warns that a same-faith succession law may change who inherits. Only the character's rite changes; titles, holy orders and faith heads stay as they are. A dead character is changed only with `--dangerous`.

## [0.5.25] - 2026-11-16

### Added
- A new edit, `set-eminent-holy-sites`, chooses which of a faith's holy sites are eminent, as its head of faith may in play. For example, `ck3update edit <save> set-eminent-holy-sites "Way of Scarcity" "jerusalem rome iona"`. Name one to three of the faith's own holy sites, by name or number. A site the faith does not hold is refused, and so are fewer than one or more than three. The refusal names the game's own rule. `--dangerous` writes the choice anyway and says it was forced. Only the faith's list of eminent sites changes.

## [0.5.24] - 2026-11-16

### Added
- Groundwork for three faith edits (choosing a faith's eminent holy sites, changing a character's faith, changing a faith's doctrines). An internal helper finds a faith, a rite or a holy site in a save by its number, its key or its name, ignoring case and punctuation. A name that fits two entries is refused with their numbers, and a name that fits none gets the nearest names. Nothing a player runs changes yet.

## [0.5.23] - 2026-11-16

### Changed
- The check of carried fields no longer warns about titles that have no capital. A title with no land has none, and the game writes them so itself: the same 544 titles lack a capital in an old 1.8 save, in the updated save, and in the game's own save of the updated one. They are mostly council and holy-order titles and the titles of religious heads. They are now listed as information, with that measurement.

### Documentation
- The README says what the update checks after it writes your save, including the fields it may have left out.
- The rules reference says that a carried custom faith gets a faith type and eminent holy sites.

## [0.5.22] - 2026-11-16

### Fixed
- A custom faith carried from an older save now has eminent holy sites. 1.20 requires every faith to have one to three; 1.8 had none. They are taken from the faith's own holy sites that the faith it was created from counts as eminent, or its first holy site when none match.

### Changed
- Every rule that builds a save entry field by field now declares, for each field the game's own entries of that kind carry, whether it copies it, works it out (and from what), leaves it out on purpose (with the measurement that showed the game does the same), or leaves it for the game to fill in when it loads the save. A test fails on any field the game has and a rule does not mention, so a field a new game version adds is caught before a player meets a blank. The check from 0.5.21 reads the same declarations.

## [0.5.21] - 2026-11-16

### Added
- `lint`, and the check `update` runs on its output, now report entries that lack a field the game's own entries of that kind carry, or leave it empty. Each line names the kind of entry, how many lack the field, and examples, so a player can see what the update left out. Where the cost is known, it says so; for example, a faith without a faith type shows a blank wherever an event names its god. The comparison is with the reference save when there is one, and otherwise with the record shipped for the save's game version.
- A field the game leaves out of some of its own entries is reported only when more of the save's entries lack it than the game's own share allows. Fields the game fills in by itself when it loads a save, and fields it leaves out on purpose, are listed separately with the measurement behind each. Kinds of entry the record has too few of to compare are listed as not checked, never as clean.
- The check takes about a minute on a large save. For a game version with no record and no reference save, it says so and is skipped.

## [0.5.20] - 2026-11-16

### Added
- The tool now ships a record, for Crusader Kings III 1.20.1.2, of which fields each kind of entry in a save carries: faiths, rites, titles, characters, contracts and the rest. It holds field names and how often each appears, never the values in them. The coming check that an updated save is complete compares against it, so that check works for players who have no reference save of their own. A record for a newer game version can be made from any save that version wrote (`scripts/make_field_baseline.py`).

## [0.5.19] - 2026-11-16

### Added
- Groundwork for a check that every entry an update writes carries the fields the game's own entries of that kind carry. A new internal helper counts, for each kind of entry in a save, which fields each entry has and which it leaves empty, and compares them with a reference save. It reads a field written on the same line as another and counts an empty value as empty, two things the earlier one-off probes got wrong. Nothing a player runs changes yet.

## [0.5.18] - 2026-11-16

### Fixed
- A custom faith carried from an older save now has a faith type, taken from the faith it was created from. 1.20 keeps the name of a faith's god on its type, so without one, event text that names the god showed a blank, as in "only ___ deserves such praise". A custom faith made from a Christian faith now names "God".

## [0.5.17] - 2026-11-15

### Added
- `ck3update edit <save> acknowledge-child <child> <father> honest|clean` makes a child born outside the marriage the legitimate child of the mother's husband. The child joins his children and loses the bastard and wild oat traits, and the save keeps the real father. `honest` leaves the truth as a secret others can discover in play. `clean` removes the secret and every mention of it.

## [0.5.16] - 2026-11-13

### Fixed
- `events` and `event-show` showed `?` as the name of a queued on_action, the game's own scheduled pulses and effects, which make up nearly half of a save's queue. They now read `on_action <name>`. Removing or rerolling one already worked.

## [0.5.15] - 2026-11-13

### Added
- `ck3update edit <save> artifacts <character>` lists the artifacts a character holds, with each one's id, type and name. It writes nothing.
- `ck3update edit <save> give-artifact <character> <artifact id>` gives a character a copy of an artifact that is already in the save. The original stays with its owner. The receiver must already hold at least one artifact.
- Tested in the game on a copy of a real campaign. A copy given to another character was kept by the game under its new id, owned by the receiver and listed in their inventory, and the original was unchanged.

## [0.5.14] - 2026-11-13

### Added
- `ck3update edit <save> event-schedule <character> <event> <date>` queues an event for a living character. The event must be one the game defines, in its own files or in a Workshop mod the save lists. `--dangerous` skips that check, for an event of a mod kept elsewhere. A date before the save's own is refused.
- Tested in the game on a copy of a real campaign. A scheduled event fired and did its work, where two unedited runs left the child unchanged. A child whose queued events were removed stayed unchanged for ten months, where the unedited runs changed him. The game later queued a new event for him by its own rules.

## [0.5.13] - 2026-11-13

### Added
- `ck3update edit <save> events <character>` lists the events the save has queued about a character, soonest first, with each one's number, date, name and seed. `event-show <number>` prints one. Neither writes anything.
- `event-reroll <number>` gives a queued event a new seed, so it rolls again when it fires. Measured in the game: a new seed changed the outcome for 7 of 22 children's events, against a 1% background. You cannot choose an outcome, because the save stores none before the event fires.
- `event-remove <number>` takes a queued event out of the save.

## [0.5.12] - 2026-11-13

### Added
- A pack can hold a view: a patch with `kind = "view"` that shows something about a save and writes nothing. `ck3update edit <save> <name>` runs it.
- An edit's code now receives a context: the save's contents, version, date and seed, and the character index. The patch guide lists it.

### Changed
- An edit written as code takes `plan(ctx, params)`. Before, it took the save's bytes. No released version had the old form.
- `ck3update edit <save> --list` reads only the start of the save, so it answers at once on a large save.
- A mistyped edit name now lists your own edits too, not only the built-in ones.

### Fixed
- `edit --in-place` no longer replaces a save that changed while the question was on screen, for example when the game saved over it. It stops and says so.
- The ledger names the save as it was read. Before, it hashed the file again at write time, which could name a newer file than the one the edit was planned on.
- When an in-place swap failed, the save lost its ledger and could no longer be reverted. The ledger now stays with the save.
- A pack meant for one campaign (`[applies] campaign`) had its edits offered on every save. They are now refused on another save game, unless you pass `--dangerous`.

## [0.5.11] - 2026-11-13

### Added
- You can write your own edits. An edit is a patch with `kind = "edit"` in a pack of yours, and `ck3update edit` offers it beside the built-in ones. It can take a character, a number or text, and use them as `@@name@@` in its paths and values. `update` never runs an edit, and `edit` never offers a fix. See [Writing a patch](docs/writing-a-patch.md#writing-an-edit).
- An edit that runs code needs its pack trusted first, with `ck3update trust`. An edit made of `[[edit]]` tables runs as it is. `ck3update edit --list` shows each edit's state, and `disable` and `enable` work on an edit's id.
- A pack can say which saves its edits are for, with `[applies] save = "..."`. `edit` refuses a save outside that span. `--dangerous` runs the edit anyway, and the ledger records what it overrode.

### Changed
- A patch's path can hold a `@@name@@` value. Before, only keys, values and payloads could.

## [0.5.10] - 2026-11-13

### Added
- `ck3update edit --list` lists the edits with their id, pack and state, and needs no save. `ck3update edit <save>` with no edit lists them too.
- `ck3update help <edit>` says what an edit takes and does, by its name or its id. An edit can be run by its id as well.
- A new page, [Editing a save](docs/editing-a-save.md), covers the edits, how to name a character, and how to undo an edit.

### Changed
- An edit's ledger entry names the pack the edit came from.

## [0.5.9] - 2026-11-13

### Added
- `ck3update edit <save> set-sex <character> male|female` changes one living character's sex. Only that character's sex flag changes. Their face keeps its genes, and the game works out heirs again by itself within a day of play. A character who already has that sex is refused, and nothing is written.
- The built-in edits now live in a pack of their own, read the same way as the update's patches. An edit's patch file can carry a `help` paragraph, and it need not give `since`.

## [0.5.8] - 2026-11-13

### Added
- Edits can take a character. You give an id, or a first name followed by a parent's first name, the house's name or a title the character holds, such as `Conchenn nic Bruide`. Words like "nic", "mac" and "of" are skipped. When several living characters match, the edit is refused and each one is listed with id, sex, age, house, parents and titles, so you can pick the id. A name nobody answers to is refused too. No shipped edit takes a character yet: `set-sex` comes next.

## [0.5.7] - 2026-11-13

### Added
- The first built-in edit, `ironman-off`. It sets `ironman=no` in a text save, in both places the save keeps the flag. A save with ironman already off is left alone. Whether the game then loads the save as an ordinary one is not measured yet.

### Changed
- The editor chooses how to read a save by its header, so a reader for binary saves can be added later. Binary saves are still refused, and the message now names their header kind.

## [0.5.6] - 2026-11-13

### Added
- `--dangerous` on `status` and `update` runs a pack even when its version span leaves the save out. Without it such a pack is skipped, as before. The plan's NOTES name each pack that runs this way, the record keeps the flag, and the checks on the output still run.
- On `edit`, `--dangerous` is written into the edit's ledger entry. Edits declare no version span yet, so the flag changes nothing else for now.

## [0.5.5] - 2026-11-11

### Added
- `ck3update edit --in-place` gives the edited save the original's name, keeping the original as `<name>.bak.ck3`. The edit's ledger moves with it, and the backup keeps the original's own ledger, so revert still works.
- A `backup` setting in the config file, `true` by default, decides whether `--in-place` keeps that backup, for `update` and `edit` alike. `--bak` and `--no-bak` decide for one run. With no backup, one line says the original is gone.

## [0.5.4] - 2026-11-11

### Added
- `ck3update edit <save> revert` undoes the last edit recorded in the save's ledger. `revert <n>` goes back to the state after edit n, and `revert all` goes back to the original. A revert is itself an edit: it writes a new file beside the save and records itself in the ledger, so it can be reverted too. Nothing is renamed or deleted. It is refused when the save has changed since its last edit, for example after the game saved over it.

## [0.5.3] - 2026-11-11

### Added
- Every edit writes a ledger beside its output, `<output name>.edits.json`. The ledger lists each edit made in that file's line, in order. Each entry holds the edit, its values, the bytes it replaced and where, and the save's hash before and after. Editing an edited save carries the earlier entries forward, so the ledger reaches back to the original. The coming `revert` reads it. A ledger in a newer format than the tool knows is refused.

## [0.5.2] - 2026-11-09

### Added
- `ck3update edit <save> <edit> [values]`, the save editor's front door. It shows the change and asks before writing when you run it at a terminal, and `--yes` skips the question. It writes `<save name>__<edit>.ck3` beside the save, which stays untouched. `--dry-run` shows the change and writes nothing. `-o` names the output, and `--force` overwrites an existing one. An edit's values come in order, or as `--<name> <value>`. A binary (ironman) save is refused, with the reason. No edits ship yet: the first one, `set-sex`, comes next.

## [0.5.1] - 2026-11-09

### Added
- The patch format has a version 2, the first step toward editing a save on purpose. A patch can say `kind = "edit"`: `update` never runs it. It can also declare typed parameters, `[params.<name>] type = "character"`, `"number"` or `"text"`, which the coming `edit` command will ask for. A patch in format 1 is read as before. A patch in a newer format than the tool knows is refused, with a line saying to update the tool.

## [0.5.0] - 2026-11-07

### Added
- A 1.8 save no longer needs the old game for R15. The tool now carries the titles of the 1.8.2 map, names only: each title, where it sits in the map, and each barony's province. Without `--old-game-dir`, R15 reads that map and settles the titles the new map removed or moved, so their holders keep them. The plan's NOTES name the map it used. On the founding campaign the result is the same, byte for byte, as with the 1.8.2 game folder. A save from another version still needs `--old-game-dir` for R15, and the plan says so. `--old-game-dir` always wins when given.

### Changed
- `update` is faster again when it runs without asking (with `--no-ask`, in a script, or with output sent to a file). On a save from an older version, the checks only word the plan's lines, so it skips them. The DETECTORS block says so, and each patch's line after the run gives its counts and what it does. Measured on the founding campaign: 427 s, against 530 s with the checks and 767 s in 0.4.30, with the same output byte for byte. `--ask` and `--dry-run` still show the full plan first, and a save already on the game's version line is still checked, because there the checks decide what runs.
- A patch that fails now stops the update at once. The message names it and how many later patches did not run. Before, every other patch ran first, which could take minutes, and still nothing was written.
- R15 has a check of its own. It counts every title it will settle, including baronies the new map moved, not only titles the game removed. Before, a save whose map moved baronies but removed no title would have been judged done and R15 skipped. No 1.8 save was affected.
- `--wos-shape` is now `--custom-faith-as` (`faith`, `rite` or `both`, as before). The old name is gone. A record from an earlier run still fills the option in.
- The README leads with `ck3update update`, which shows the plan and asks. `status` is optional. An advanced example explains each option.

### Fixed
- R25's and R19's checks see the same inputs as their rules (the old game's folder; the transplanted characters).

## [0.4.31] - 2026-11-07

### Changed
- `update` is faster on large saves, with the same output byte for byte. The update edits a save many times, and after each edit it used to find every top-level section again, about 6 seconds each on a large save. It now moves the positions it already knows by the size of each edit, and the lint uses them too. Measured on three saves of one campaign: 17-31% faster, 767 s -> 530 s on the largest.
- `CK3UPDATE_CHECK_INDEX=1` checks every such shortcut against the slow way and stops with an error on any difference. It is for testing, and slower.

## [0.4.30] - 2026-11-06

### Added
- At a terminal, `update` prints the plan and then asks "Run the update now? [y/N]". Nothing is written unless you answer yes. A script, a pipe, or output sent to a file runs without asking, as before. `--no-ask` never asks. `--ask` asks even then, and refuses when there is no terminal to answer from.
- `update` reuses the checks of a `status` run made just before it on the same save. On the founding campaign the plan took 20 seconds instead of two minutes, and the updated save came out the same. Only checks that found a step needed are reused; the rest are checked again. A different save, even one in the same file, a changed option, or a new version of the tool means every check runs again. The checks are kept for a day, beside the speed-up cache.
- `[cache] plans` in the config file turns the reuse off. `ck3update cache clear` now removes the kept checks too.

## [0.4.29] - 2026-11-06

### Added
- Old faces are read without the old game or the old portrait-mod builds. The update ships small built-in tables of the face genes of the old game (the 1.7 and 1.8 versions) and of the 2022-2023 builds of Community Flavor Pack and Ethnicities and Portraits Expanded. Each table holds names only (gene names, template names, index numbers), none of the mods' own work. `--old-game-dir` and `--old-portrait-mods` still work and win when given. On the founding campaign the update with neither gives the same 11,230 faces as with both.
- When a portrait mod the save used is installed today in a newer build, the update reads the save's faces both ways and keeps the one that fits them. A newer build reads old faces wrongly, so being installed is not enough; on the founding campaign today's builds would misread about 13,600 face values in the first 3,000 faces, and the tables misread 7. The plan's notes say which was kept, and on what counts.
- `scripts/gene_table.py` writes such a table from any build, so more can be added.

### Changed
- The plan's note on face genes the update drops counts them after the renames and merges, and names the build each came from ("4 genes the faces use were dropped: ... (from epe_1.6.0)"). It used to say 6, counting the 2 the update carries. It suggests changing the playset only when a portrait mod you have installed, but not turned on, defines one of them; otherwise no playset can bring them back, and the note says so.
- The FACES block says what stands in for a portrait mod the save lists but you do not have, and what is installed now: "cfp_3.1.5: not installed; read from the built-in table (Community Flavor Pack 3.1.11, names only); installed now: Community Flavor Pack 3.3.7 (Workshop 2220098919)".

## [0.4.28] - 2026-11-06

### Added
- A new default rule, R31, repairs a vassal with no vassal contract. Such a ruler's title answers to a liege, but he pays no taxes and raises no levies, and the current game never makes one; a save edit can leave one behind. R31 writes the missing contract with his liege, in the form his government uses. `status` names each ruler it will repair. To keep them as they are (an edit you made on purpose), give `--rules all,-R31`, or run `ck3update disable R31` once. On the founding campaign it repairs two barons.

### Changed
- `update` and `status` refuse a pack you named with `--pack` when one of its patches cannot run for a missing variable. The refusal names the variable and how to give it, and nothing is written. Before, the patch was skipped with one line in the plan and the save was written without it. A pack in your packs folder is still skipped as before.
- A pack named with `--pack` that does not apply to the save (its version span) no longer passes silently: the plan's notes say so, and the run goes on without it.

## [0.4.27] - 2026-11-06

### Changed
- The new rulers the update places follow the game's own rules more closely:
  - A landless seat that is its holder's own office goes to the ruler of the land it stands on. On the founding campaign, the seat of Constantinople goes under the player, who rules Constantinople.
  - The Byzantine noble families are no longer placed under the player. A noble family belongs inside a realm whose government keeps noble families, and the game itself removes a family title outside one. Left unplaced, their titles go vacant as most of them already are at a new game's start. They hold no land, so nothing on the map changes.
  - Holy orders, mercenaries and adventurers are never placed under anyone, as the game's rules say.
  - Where the campaign would give a new ruler a kind of liege the current game never pairs him with, he stays with his current-game liege if that liege still rules.
- Each character the update copies in now has a liege and a vassal contract that agree. Tributaries keep their contract alone, as the game writes them.
- `update` shows what it is doing while it works. A spinner names reading the save, each patch as it runs ("running R11 empty-modifiers (10 of 29)"), the lint and the write. Before, it printed nothing for minutes between the plan and the result. `--plain`, `-q`, `-v`, `NO_COLOR` and a pipe turn it off.

## [0.4.26] - 2026-11-05

### Changed
- The rulers the current game adds to the new-map regions now take a place in the realms around them. A new ruler whose capital, or most of whose counties, the new map carved from land your realm held becomes a vassal inside your realm, under whoever ruled that land. Elsewhere a new ruler keeps the place the current game gives him, under the campaign's ruler where the current game puts him under a title the campaign holds. You never gain a vassal on land your realm did not hold. On the founding campaign that is 40 rulers. Among them are the archbishops of France under the King of France, Rome and Ravenna under the Papal State, York, Split and Constantinople's noble families under the player, and the former Caspian-Pontic emperor and his seven counties under the Duke of Pecheneg. Holy orders and the rulers the current game leaves independent stay independent. Each placement is listed in the report with its reason.
- The progress spinner is in colour: the star yellow, the stage cyan, its counter bold, the seconds dim. `--plain`, `NO_COLOR` and a pipe still turn colour off.

### Fixed
- The update's report listed 95 holy sites as lost even though the new-map step gives each its barony back. They are now listed as recovered, and only sites with no home in the current game stay under "lost". On the founding campaign that is one, a custom faith's site.

## [0.4.25] - 2026-11-05

### Changed
- The lint report `update` writes beside the save (`<save>.lint.json`) now names every key the game will drop when it loads the save, with its count. Before, it named the first 25. On the founding campaign that is 2,156 references.
- Each entry of the table of renamed keys now names the game version that dropped the old key, from the game versions 1.8.2 to 1.20.1.2.
- The update's report lists the old plot fields the current game has no place for under "lost", with how many plots had each. On the founding campaign: the success chance and its owner's share on 1,334 plots, and the "finished" flag on 10.

## [0.4.24] - 2026-11-05

### Fixed
- Plots carried from an old save are written in the current game's layout. The update now does what the game did when it loaded one. It drops the old success fields, writes the target in its new form, and gives each plot the game's starting values. On the founding campaign it matches the game's own output on all 1,334 plots, apart from the order in which the game lists a plot's script variables. The game no longer logs "Unexpected token: owner_influence" once per plot when the save loads.
- A carried plot still starts near the beginning of its first phase, as the game starts it. Older versions counted progress to 10, and the current game counts each phase to between 70 and 730. Carrying progress across in proportion is planned.
- A correction to 0.4.19's note: 1,268 of the 1,334 carried plots were given a secrecy, not all of them. The others already had one, or are of a kind the game does not define.

### Changed
- Artifacts that gave +4 opinion with all vassals now give exactly +4, as +3 and +1. Before, they gave +5. These are the same two bonuses used for old +3 and +1 artifacts, with their small extras.
- The README says what the update carries across.

### Added
- Contributing guidance: what every change must keep, how to report a bug, and what a pull request must say in the author's own words, including which AI tools were used and how the change was checked. A pull request template asks the same questions, and `AGENTS.md` gives AI coding agents the project's rules.

## [0.4.23] - 2026-11-05

### Changed
- An artifact bonus at a strength the current game no longer has keeps its full value. The update adds up smaller steps of the same bonus to match it exactly, so a −7% building cost becomes −4% and −3%. Before, it dropped to the nearest step the game keeps. When no exact sum exists, it still takes the nearest step.
- On the founding campaign this keeps the Stone of Scone at −7% and the Bengali Crown at −5%.

## [0.4.22] - 2026-11-05

### Fixed
- Artifacts keep their pictures and models. The current game renamed some artifact pictures, the armour artifacts' 3D models and one coat-of-arms emblem, so items like Excalibur and the Skull Cap of Charlemagne showed no picture. The update now points them at the new names. On the founding campaign that is 470 references.

### Changed
- Artifacts that gave +2 opinion with all vassals now give +5 and −3, which adds up to +2. The current game has no +2 of its own.
## [0.4.21] - 2026-11-05

### Added
- Agents who had joined a plot in the old save keep their place. They take the plot's agent positions, strongest first. On the founding campaign that is 107 of 180 agents. The rest were in plots the current game gives no positions, or beyond the positions a plot has.
- A new page, [What doesn't carry over](docs/not-carried-over.md), lists what an old save has that the current game no longer keeps, and where to ask for it back.
- Troubleshooting now explains the crash when saving an updated campaign while the game runs, and the workaround: pause first.

### Changed
- Artifacts that gave +3 opinion with all vassals now give exactly +3, with a little prestige, instead of +5.

## [0.4.20] - 2026-11-04

### Added
- A county's "Tax Relief" from an old hold court becomes the current game's own "Tax Relief". The event that gave the old one is gone. The current one is stronger: half the tax and more opinion, where the old one also slowed development.
- On the founding campaign that is 7 counties.

## [0.4.19] - 2026-11-04

### Added
- The plots the old save was running carry on. The old game marked every scheme in a way the current game reads as frozen for good, so murders, seductions, lessons and the rest never moved. They now run again.
- Each carried scheme also gets what the current game's start-up would have given it. A scheme with a secrecy starts at the formula's base value instead of an error. Hostile schemes like murder get their empty agent positions, so agents can join.
- On the founding campaign that is 1,334 schemes, each given a secrecy, and 275 given agent positions.

## [0.4.18] - 2026-11-04

### Added
- A marriage the old save marked childless stays childless. An older game gave the rejected spouse a "Rejected From Marriage Bed" bonus. The current game marks it as a hidden relation between the two spouses instead. The update gives each living character who had the bonus that relation with each living spouse.
- A county's "Rice Fields" becomes "Agricultural Innovation". The same Iberian event gives it in the current game, with the same effect.
- On the founding campaign that is 47 characters (36 with a living spouse) and 2 counties.

### Changed
- `ck3update status` names the two houses of each house feud it will carry.

## [0.4.17] - 2026-11-04

### Added
- House feuds carry over. An older game ran each feud between two houses as a story, which the current game no longer runs. The update turns each one into the current game's own house relation at the feud level, so the two houses stay at odds until they reconcile in play.
- On the founding campaign that is 2 feuds.

## [0.4.16] - 2026-11-04

### Added
- Artifacts that gave "+opinion with all vassals" keep a bonus with all vassals. The current game dropped that bonus, so the nearest bonus it defines that does nothing else takes its place:
  - +3 and +4 become +5;
  - +1 stays +1, with two small extras.
  - The current game has no bonus at +2. Those artifacts wait on a check of how a replacement shows in game.
- On the founding campaign this covers 39 artifacts.

## [0.4.15] - 2026-11-04

### Added
- More of what the current game renamed now carries over under its new name:
  - Chu-ko-nu regiments become Shenbigong. The current game's repeating-crossbow innovation now unlocks them for the same cultures.
  - The completed Bombard innovation becomes Gunpowder, its successor in the same era.
  - The medium animal-hide artifact look becomes the large hide, which hangs in the same wall slot.
  - Artifact bonuses at a step the current game no longer has take the nearest step it keeps.
- On the founding campaign this keeps 25 regiments, the innovation for 229 cultures, 49 artifact looks and 5 artifact bonuses.

### Docs
- The note on face genes no portrait mod defines moved from the README to the troubleshooting guide.

## [0.4.14] - 2026-11-04

Developer tooling only. Nothing a player runs changes in this version.

### Fixed
- The test harness's autosave guard now also puts back an autosave the game renamed away during a test run. Before, a batch of runs could leave the user's own autosaves missing.

### Added
- Tools for diagnosing a game crash from its crash dump, and for repeating a crash test across several saves.

## [0.4.13] - 2026-11-04

### Added
- The Hawk of Quraysh modifiers keep working. The current game corrected their spelling (Quarysh became Quraysh), and an older save still used the old name, so the game dropped them on load. One character on the founding campaign keeps the bonus.

## [0.4.12] - 2026-11-04

### Changed
- `lint` no longer calls the cultures' old innovation-spread fields "converted on load".
  - The game drops them, and with them the innovation each culture was learning.
  - They are now listed as rejects that say what is lost and name the step that keeps it.
- `lint`'s warning about cultures missing from the game's list of template cultures now says what goes wrong: scripts that name the culture cannot find it.

### Docs
- The lint guide and "Differences from the game" describe the cultures' spread targets and the renamed perks, regiments and artifact bonuses.

## [0.4.11] - 2026-11-04

### Added
- Each culture keeps the innovation it was learning from a neighbour, a co-religionist or its realm.
  - Older saves name that innovation in a field the current game no longer reads, so the game forgot it on load. The progress was kept, but the culture lost track of what it was picking up.
  - The update now writes it where the current game reads it.
  - On the founding campaign that is 201 cultures, and 407 fewer errors when the save loads.

## [0.4.10] - 2026-11-04

### Added
- A new step renames perks, regiments and artifact bonuses that the current game no longer has to the ones that replaced them. Without it, the game deletes them when the save loads.
  - The Scholar perk becomes Erudite, which sits in the same place in the same tree.
  - Teutonic Knights become Order Serjeants: the holy-order heavy infantry with the nearest strength.
  - An artifact's bonus to scheme power becomes the same bonus to scheme phase duration, for the same scheme and tier.
- Each replacement was chosen by what the thing is, never by its name alone.
- A key is renamed only when neither the game nor the save's mods still define it, and its replacement is defined. Anything else is left as it is and listed in the report.
- On the founding campaign this keeps 142 characters' Scholar perk, 11 regiments and 247 artifact bonuses.
- `status` counts what the step would rename.

## [0.4.9] - 2026-11-04

Developer tooling for comparing an updated save with the game's own re-save of it. Nothing a player runs changes in this version.

### Added
- A way to have the game re-save an updated save straight after loading it, with nothing played, for comparison.
- Probes that compare culture entries, county cultures and characters' cultures across the original save, the updated save and the game's re-save.

## [0.4.8] - 2026-11-04

### Changed
- The face changes are on by default: `renames`, `merges`, `fallback` and `known-genes`. An update now carries more of each old face without any option.
- `--face-changes none` brings back 0.4.0's faces, and a list picks some of the changes.
- On the founding campaign the difference is small: spot checks in the game found the faces close to before, with the late-2022 eye genes of about 2,700 newer characters now kept.

## [0.4.7] - 2026-11-04

### Added
- `--face-changes known-genes` carries face genes that a later build of a portrait mod added to every face, without that old build.
  - The tool ships a small table of them: gene and template names only, none of the mod's own work.
  - It knows Ethnicities & Portraits Expanded's three genes from late 2022: the lower-lid size and eye-shape genes, which today's build still draws, and a hair-aging gene it no longer has.
  - A face that carries those genes keeps their values. Every other face is read as before.
  - Off by default, like the other face changes. The update's report counts the faces it read this way.

## [0.4.6] - 2026-11-03

### Documentation
- A hand-run checklist for the face changes (`tests/checklists/v0.4.5__Feature__face-changes.md`): the default left unchanged, each switch and its report, the wrong-layout warning, and a side-by-side screenshot round in the game.

## [0.4.5] - 2026-11-03

### Changed
- `status` warns that the save's old portrait mods are probably not the ones its faces were made with only when a real share of the faces disagree with them: at least 0.1% of the face templates it reads. A handful below that is still counted, with a line saying it is too few to doubt the mods. It is usually one template a single mod build added. Before, a single one raised the warning.
- The update's report gives the number of face templates read beside that count, and whether it reached the warning.

### Documentation
- The rules reference describes `--face-changes` (renames, merges, fallback) and the warning's threshold.

## [0.4.4] - 2026-11-03

### Added
- `--face-changes merges`: carries a face gene that a portrait mod folded into another gene. The first one it knows is Ethnicities & Portraits Expanded's second eye-fold gene, which today's build moved into its main eye-fold gene. The old value is carried only where the face has no eye fold of its own, so nothing the face already has is replaced.
- `--face-changes fallback`: when a portrait mod removed or renamed a face template, the face takes the closest-named template still there, instead of the gene's first template. It never lands on a template that draws nothing ("no beard", "no scar") unless the old one was one too. The update's report lists each template it moved this way.
- Both are off by default. They combine with `renames`, as in `--face-changes renames,merges,fallback`, and the choice is kept in the update's record.

## [0.4.3] - 2026-11-03

### Fixed
- The update's report no longer lists a face gene as "carried under a new name" when the portrait mods you have installed do not contain the new name. Such a gene is reported as dropped, which is what happens to it.

## [0.4.2] - 2026-11-03

### Added
- `--face-changes renames` (on `update`, `status`, `migrate` and `check`): carries a face gene that a portrait mod renamed between builds under its new name, instead of dropping the old gene and giving the new one a neutral value. The first rename it knows is Ethnicities & Portraits Expanded's head-roundness gene. Off by default, so faces come out as in 0.4.0 unless you ask for it; `--face-changes none` says so explicitly. The choice is kept in the update's record, so a re-run repeats it. The update's report lists which genes were carried under a new name.

### Changed
- The help's first lines now say the README's Quick start walks through every step, and the reference-save step reads "save as soon as it loads, before you unpause" (in `ck3update`, `reference-mod`, `status` and the docs).
- The download-statistics page's banner is the original with a transparent background, so it blends with the page.

## [0.4.1] - 2026-11-03

Developer tooling for the work on carrying more of each face (#40). Nothing a player runs changes in this version.

### Added
- A way to compare a character's face as the old game drew it with how the updated save draws it today: scripts that launch an old game build or today's game on a staged test save, put any character's face on the player's portrait, close the game afterwards, and crop the portraits side by side.
- A guard for the game's Documents folder around those runs. It backs up the settings and mod list, puts them back afterwards, never writes a save, and reports anything it could not restore.
- Probes that measure which genes of an old portrait-mod build carry over to today's: by the face shapes each gene moves, by whether each saved face's template still exists, and by fitting saved faces against candidate mod builds.

## [0.4.0] - 2026-11-03

The first release on PyPI: `pip install ck3-save-updater`, then `ck3update`. It brings an old Crusader Kings III save forward to the game version you have installed, and was measured end to end on one campaign of 34 mods, from 1.8.1 to 1.20.1.2. Everything in 0.3.x below is part of it. In short:

- `ck3update status "My Save"` says what an update will do, and whether it can, before anything runs; `ck3update update "My Save"` writes the updated save beside yours and never changes the one you give it (unless you ask for `--in-place`, which keeps the original as `<name>.bak.ck3`).
- It finds the game, your save folder and the reference save by itself; `ck3update reference-mod` makes the bookmark mod for a reference save on your campaign's date. The README's Quick start walks through it, the game's part included.
- Religion is rebuilt from the reference; a save from before the 1.13 map rework gets the new map's regions and their people; faces are carried into the gene layout of the portrait mods you play with.
- Your own fixes go in a packs folder; `ck3update -h` lists every command by what it is for, and `ck3update help <rule>` explains each rule.

The built-in rules cover saves from 1.8 on; an older save is refused with the gap named.

### Added
- Download and install tracking ([ghtraf](https://github.com/djdarcy/github-traffic-tracker)): a daily workflow keeps the Installs badge and the [stats page](https://djdarcy.github.io/ck3-save-updater/stats/) current.

## [0.3.30] - 2026-11-03

### Fixed
- `update --in-place` names the lint report by the file that exists (`<name>.lint.json`), not by the temporary name the report had for a moment before the swap.

### Changed
- The README's Quick start says what its commands write (a small mod in the game's mod folder, a new file beside your save) instead of "every command is safe to run"; the reference bookmark is turned on with no other mod that changes bookmarks; "Before you start" lists four things, and its `reference-mod` example no longer passes the `--out` it does not need.
- [The reference save](docs/reference-save.md): `status` and `update` find the reference by themselves; a reference named on another date is refused for the new-map steps; `--out` must name a folder that exists.

## [0.3.29] - 2026-11-03

### Added
- Faces (R19, dna-layout, on by default): every face (`dna=`) is rewritten from the gene layout it was written in to the layout you will load with, gene by gene and template by template by name, and `portraits_version` is set to the target's, so the game keeps the faces instead of making up new ones. The source is the save's own layout (its game's genes, from `--old-game-dir` when given, plus the portrait mods it lists), or the reference save's for characters the transplant adds; the target is the installed game's genes plus the portrait mods the launcher enables (`dlc_load.json`), or `--portrait-mods`. `status` shows both in a new FACES block; the report lists every character under its outcome. `--no-dna` turns it off. An unmodded save needs it too: 1.20 put `no_eyes` and `no_teeth` first in their genes' template lists, so a 1.8 face carried as it is would load without eyes or teeth, and without an error.
- `--old-portrait-mods <id-or-folder>,...` (migrate, status, update, check): the portrait mods the save was written with, for R19's source layout, when the installed builds have updated or gone; an entry that is neither an installed mod nor a folder is refused. The record keeps it for the campaign's next update. The plan names every source mod and where it came from, counts the template indexes the source layout does not define (the sign it is not the save's), and says when the target layout drops genes the faces use.

### Changed
- `--portraits-version` is gone from `migrate`, `status`, `update` and `check`: R19 sets the target's portraits_version, and R7 no longer touches it. A record that stores one still reads; the plan says once that it is no longer used.
- lint's "Unexpected DNA string length" expects the length of the layout you load with (the game's genes plus your portrait mods), not vanilla's.

## [0.3.28] - 2026-11-03

### Changed
- The sample pack (`_example-pack` in your packs folder) now changes the name the load screen shows for the save, to "Edited with ck3update", with `set` on a key every save has, so you can see a pack of your own at work. It used to add a `migrated_by` key the game does not know, which the game reports as an error when the save loads. A packs folder made by an earlier version keeps its old sample: delete `_example-pack` and run any command to get the new one.
- The insert example in [Writing a patch](docs/writing-a-patch.md) no longer uses an unknown key, and the guide says to insert only keys the game itself writes.

### Added
- A test that no shipped rule and no sample patch writes a key the game does not define, checked against the keys of a save the game wrote itself.

## [0.3.27] - 2026-11-02

### Changed
- The new-map steps are on by default (`transplant = "auto"`): a save from before the 1.13 map rework gets the regions the new map added whenever a reference save is found, with no `--transplant` flag; a newer save is untouched. `--transplant off` (or `transplant = "off"` in the settings file) leaves them out. The Quick start and the docs drop the flag.

### Added
- A reference save named with `--reference` (or `CK3_REFERENCE_SAVE`) on a date other than the save's own is refused when the new-map steps would run, since they copy the new regions' rulers and families as the reference has them: the plan says both dates and how to make one on the right date. The reference the tool finds by itself is already on the save's date; a reference used only for religion may be from any date.

## [0.3.26] - 2026-11-02

### Added
- A Quick start in the README: install, make the reference save (the command, then each step in the game's launcher and menu), `status`, `update`, and loading the result.

### Changed
- `ck3update` alone, and the top of `ck3update -h`, give the three steps in order: the reference save's bookmark mod (and what to do in the game), `status`, `update`, pointing at the README's Quick start for the rest.
- `ck3update reference-mod` writes into the game's own mod folder when `--out` is not given (found the way the save folder is, OneDrive included). Its closing lines name the mod as the launcher lists it, and say that `status` and `update` find the new save by themselves.
- [The reference save](docs/reference-save.md) walks through `status` and `update` instead of `migrate`.

## [0.3.25] - 2026-11-02

### Added
- `ck3update -h` says where to start: three lines (`status`, `status "My Save"`, `update "My Save"`), then every command once, grouped by what you want to do (updating a save, when something looks wrong, your own packs, setup, advanced), instead of one flat list of twenty.
- `ck3update` with nothing after it prints the same "start here" lines and how to see every command, instead of an error.
- `ck3update -V`, the short form of `--version`.
- The release checklist (`tests/checklists/v0.4.0__Epic__general-updater.md`): from `pip install` to an updated save, on copies, for a person to run before 0.4.0; and the first sweep's results (`tests/checklists/results/`).

### Changed
- `ck3update <command> -h` opens with a line saying what the command does.

## [0.3.24] - 2026-11-02

### Fixed
- An `--old-game-dir` that is not a folder, or not a game's `game` folder, is refused at once with how to fix it. Before, a mistyped path was taken as an old map with no titles: the update ran on, and two baronies ended up with no county above them (a lint error in the output).

## [0.3.23] - 2026-11-02

### Changed
- The block-index cache is on by default: a second `status` or `update` on the same unchanged save skips rebuilding the index. Only the newest 2 saves' indexes are kept (about 140 MB each for a large save), none longer than a day; the plan's DETECTORS block says when it wrote or read one and where; `[cache] index = false` turns it off.

## [0.3.22] - 2026-11-02

### Added
- An optional cache of each save's block index: with `[cache] index = true` in the settings file, the index the `**` patches search with is kept in a temp folder the tool names, so a second `status` or `update` on the same unchanged save loads it (0.2 s) instead of building it again (about 8 s on a large save). Off by default. Entries older than a day are removed when a new one is written; `ck3update cache where` shows the folder, `ck3update cache clear` empties it. An entry is used only for the exact same bytes. See [Configuration](docs/config.md).
- A glossary (`docs/glossary.md`): every word the tool uses that a player may not know (the reference save, the transplant, packs and patches, the plan and its verdicts, detectors, the record, lint), and every header `status` prints, each with where you meet it.

### Changed
- A save one hotfix behind the game is ALREADY CURRENT "on the game's version line (1.20)", no longer said to be "at the game's version".
- Verbs agree with their lists: "needs R14, R16, which are skipped" ("which is skipped" for one), and "name them in --rules" for several rules turned off.
- RECORD's pre-filled inputs: one row each, a long path or a list on its own lines under the value column, and the record they came from named once at the end.
- R23's detector counts only the nicknames R23 can write a text for (from the game and the save's listed mods). One whose text no listed mod has is reported apart (`not fixable: 1 nickname whose text no listed mod has`, and in the notes); a save with only such nicknames is ALREADY CURRENT. One nickname reads "1 nickname without text".
- A run patch whose `done_command` `status` runs says so on its row ("runs `<command>` to check").
- `ck3update help <patch id>` for a patch whose pack is not installed says "no pack found holds patch <id>" and points at `ck3update packs`.
- The README now leads a first-time player from `pip install` through what to have ready, `ck3update status` and `ck3update update`, to what to do when a plan is refused, and says plainly what has been measured (one 34-mod campaign from 1.8.1 to 1.20.1.2) and what is only expected. "Updating a save" follows the same order, with the step-by-step `inspect` / `check` / `migrate` flow kept at its end.
- The README's badges: the PyPI version, release date, downloads, CI, Python, licence, discussions and platforms.
- The package's licence metadata is the current form (`License-Expression: PolyForm-Noncommercial-1.0.0 AND LicenseRef-ck3-save-updater-grant-back`, with the licence files included), which PyPI shows on the project page.
- Platform support says what CI does on Linux: it builds the package there; the test suite runs on Windows.

## [0.3.21] - 2026-11-02

### Changed
- `status` and `update` are faster on large saves: the rules that search the whole save for what they fix (R5, R11, and any pack patch whose path uses `**`) find where each match sits from an index of every block, built once per save, instead of walking down from the top for each search. On the founding 1.8.1 save (222 MB), the checks `status` runs before anything else went from 215 s to 98 s, and a full `update` from 678 s to 542 s, with the same output byte for byte. The patch path syntax is unchanged.

## [0.3.20] - 2026-11-02

### Changed
- `status`, `update` and `check` read the save once for checks that several rules share: the new-map rules (R14, R16, R17) share one check, the religion rules (R8, R9, R10, R12) another, the dead-title rules (R6, R15) a third. Each check's answer is kept only for the save in memory it was made from, so a dry run and a real update never share an answer.

## [0.3.19] - 2026-11-01

### Added
- `status` and `update` print their plan as blocks: a header in capitals (`SAVE`, `GAME`, `REFERENCE`, ...), then one fact per line as `field: value`, laid out for the terminal's width (between 60 and 120 characters). A value too long for the line continues under its own column, never under a header; the patches table keeps its columns, and a reason too long for its row goes on the line below it.
- A `[display]` table in the settings file chooses the layout: `gap` (the spaces after a header, default 2), `spacing` (`"compact"`, no blank lines, the default; or `"blank"`) and `align` (`"flow"`, the default: each block as tight as the gap allows, a one-line block keeping the column of a wider block above it; `"global"`: every colon in one column; `"blocks"`: every header padded to the longest). A value that is not valid stops the command, naming the file and the setting.
- [Configuration](docs/config.md): every setting in the settings file, `[display]` with the three layouts side by side, and the environment variables.
- While `status` or `update` reads and judges a save, a spinner on the terminal names the stage running (`reading the whole save`, then `checking R23 nickname-text (11 of 19)`) and the seconds so far, and is erased when the plan prints. It is drawn only on a terminal, and never with `--plain`, `-q` or `NO_COLOR`.
- `--plain` on `status` and `update`: no colour and no spinner, for pasting the output.
- The verdict line ends with the time the command took; the `DETECTORS` block shows the read of the save (its size and seconds) apart from the judging (the steps and their seconds, and the three slowest).
- The `SAVE` block shows the save's seed (its `random_seed`), which names its save game: the value a pack's `campaign` scope uses.

### Changed
- A plan that is already refused (several saves could be the reference, a gap no pack covers, no game found) does not read and judge the whole save: the refusal is the answer, in about a second instead of minutes on a large save. `DETECTORS` says they were not run and why. `status` and `update` still make the same plan.
- `status` without a save prints the game and the save folder as blocks too.
- The repository is now https://github.com/djdarcy/ck3-save-updater: the package's URLs (PyPI's links), the README's badges and links, and the changelog's compare links name it (the old URL redirects). The config and cache folders, the `ck3-save-migrator` command alias and the `ck3_save_migrator` package keep their names.
- The roadmap (`ROADMAP.md`) is the plan in prose: where the tool comes from, what 0.4.0 holds and what is left before it, what comes next in order, and what the tool will not do.

### Fixed
- `ck3update disable`, `enable`, `trust` and `untrust` keep the `[display]` table when they rewrite the settings file (a table they do not know is still not kept; written down as a known gap).

## [0.3.18] - 2026-11-01

### Added
- Detectors: `check`, `status` and `update` judge each built-in rule needed (with a count of what it fixes) or done, read only, instead of "unknown": R2, R21 and R23 run their own matcher without editing, and the others use the lint check that sees what they fix. The plan reads the whole save once for them and says how long it took (`--no-detect` skips it). A save already on the game's version line is re-checked: a rule its record shows applied, or whose detector finds nothing, is skipped; one whose detector finds something runs (READY, and `update` writes a new save); one that cannot be judged, and the transplant, run only when `--rules` names them. The re-check is skipped when the record says this tool version updated the save.
- lint: a mercenary company whose title key is `x_mc_<another company's id>` is a warning (a candidate check; no rule behind it).
- A record per save game: after each successful `update`, a row (inputs, outputs and their hashes, patches, game version, the inputs used) is added to `games/<random_seed>.toml` beside the config file. `status` and `update` show it and pre-fill any input not given from its latest row; a recorded folder that is gone is not used. `--no-record` turns it off. `update --in-place` replaces the save, keeping the original as `<name>.bak.ck3`.
- `update` and `status` decide everything before anything runs. A pack can be for one save game only (`campaign` in `[applies]`). A save one hotfix behind the game is already current. The reference save is looked for only when a patch that will run needs one. A run patch's unmet `needs` and its done check (`done`, or `done_command`) skip it, saying why. `--var <patch id>.<name>` gives a variable to one patch. `ck3update help <id>` explains a rule, patch or pack. `--transplant auto` (or `transplant = "auto"` in the config) selects the new-map rules when a save crosses the 1.13 map rework and a reference is present; it is off by default.
- `ck3update setup` (run it as `python -m ck3_save_migrator setup` when `ck3update` is "not recognized"): says where pip put the command and, on Windows, offers to add that folder to your user PATH, through dazzlecmd-lib's self-setup (now a dependency, loaded by this command only). `--dry-run` prints what it would do and changes nothing in PATH or the registry (on some terminals it writes small helper scripts to your temp folder); `--yes` does not ask.

### Changed
- lint: the six `Unexpected token` families the game converts on load (schemes `owner_influence` and `ready`, culture_manager `exposure_type` and `exposure_marker`, landed_titles `localization_key` and `renamed`) are info, not rejects. "title names only inside title_name_data" also fires on a title with inline names and no `title_name_data`.
- A bare `--var name=value` (or a bare key in a `--vars` file) reaches every selected patch of one pack that needs it; it is refused only when patches of different packs need it (an earlier change in this release refused any two patches that needed the same name).
- The config file and the JSON reports (the `--report`, the lint file beside each output, `lint --json`, `gamediff --json`) are written atomically, through dazzle-filekit: a crash, a full disk or a kill mid-write leaves the old file whole instead of a torn one. Their bytes are unchanged.
- `ck3update tools run` runs a script directly, `[python, <script>] + args`, the same way a run patch's `tool =` does: nothing extra to install (the `[tools]` extra is gone), no cache folder written (`--cache-dir` and `CK3SM_TOOLS_CACHE` are gone), and a scripts folder holding an `__init__.py` no longer breaks it.

### Fixed
- `status` on an up-to-date save no longer refuses because several saves in the save folder could be the reference: the reference is only looked for when something that will run needs it.
- `--show`'s help lists every output channel (`gamediff` was missing).

## [0.3.17] - 2026-10-31

### Added
- `ck3update update "<save>"`: one command that brings a save to the installed game's version. It works out a plan first and runs exactly that plan: it finds the game, reads the save's version and date, chooses the patch packs whose declared version span covers the gap, finds a reference save, and writes `<name>__updated__<game version>.ck3` beside the save (never over it; an existing output needs `--force`). `ck3update status "<save>"` prints the same plan and writes nothing; `update --dry-run` runs every patch in memory and prints the plan with each patch's counts. A save already at the game's version is reported "already current". A version gap that no pack covers is named and refused. Exit codes are `migrate`'s. `migrate` is unchanged and stays the lower-level command.
- The plan picks the reference save from the save folder by itself: a save written by the game's version on the campaign's date, never one that descends from the save being updated (they share the campaign's random seed) and never this tool's own output. When several could be the reference, it refuses and lists them, so you choose one with `--reference`.
- Patch packs can declare which save and game versions they apply to (`[applies]` in `pack.toml`) and where their patches run (`after = "<patch id>"`). See `docs/writing-a-patch.md`.
- Your own packs folder: every pack in it runs on every update. A pack that runs code (a script or a program) runs only after you trust it once with `ck3update trust <pack>`, and stops again if any of its files change. `ck3update packs` lists them; extra folders can be added in the config.
- Finding the game and the save on any machine: the Steam library is read from Steam's own records, the game's version from its launcher files, and a save can be named by its file name in the game's save folder.
- `ck3update reference-mod`: writes a small bookmark mod that starts a new game at your campaign's date, so you can make the reference save the update needs. It picks the ruler from the game's own history files.
- A new default rule writes the text of each character's nickname, which 1.20 expects beside the nickname itself; without it, nicknames show garbled in game.
- Colour in the terminal: the plan opens with its verdict (READY, ALREADY CURRENT or REFUSED), section labels are bold, paths cyan, patches that run green, skips you can fix yellow, refusals red, notes grey. Colour is on in a terminal and off when output is piped or when `NO_COLOR` is set; `CK3UPDATE_COLOR=never` or `=always` overrides it. The colour helpers are a copy of dazzlecmd-lib's, whose 0.10.35a0 release adds the same blue.
- The README as a tutorial, with topic pages under `docs/` (rules, options, reports, lint, troubleshooting, the new-map regions, the reference save).
- A diagnostic that thins a save's population for testing (`docs/thin-population.md`).

### Changed
- A refusal is printed once, at the end of the plan, with the fix on the next line, and a list of files names their folder once.

### Fixed
- savediff no longer reports false alarms for 1.20's dead characters written twice or for the 64-bit "none" id.

## [0.3.16] - 2026-10-30

### Changed
- Renamed for PyPI: the project installs as `ck3-save-updater` (`pip install ck3-save-updater`) and its command is `ck3update`. The old command, `ck3-save-migrator`, still works as a second name for now. The settings folder keeps its old name (`%APPDATA%\ck3-save-migrator`, `~/.config/ck3-save-migrator`), so an existing config keeps working. The Python package inside is still `ck3_save_migrator`, and the GitHub repository keeps its name.
- The README and `docs/updating-a-save.md` describe the early release: what is proven (a 1.8.1 campaign with 34 mods loads and plays in 1.20.1.2, and the update is reproducible, comparing saves by content), and what is not handled yet.

### Added
- Performance notes for large updated saves: two vanilla top-bar alerts that each cost about half a second per check, and portraits recalculated every 30 frames, with the workarounds for both. A packaged performance mod is planned.
- A short list of mods known to misbehave in 1.20 (Better Barbershop).
- savediff's reference graph, a diagnostic library inside the package (not used when updating a save): which record points at which by id, with checks for broken references, liege cycles, duplicate ids, a primary title outranked by another title of the same ruler, and title keys that break a naming rule, plus a way to compare one record's links across two saves.
- Diagnostic scripts used to find the causes of the stalls in large updated saves (per-thread CPU timing, stack sampling inside a stall, reading which top-bar alert the game is checking) and to compare which fields a save's characters and other records carry against a save the game itself wrote.

## [0.3.15] - 2026-10-28

### Added
- `--rules` can leave a rule out: `--rules all,-R21`, or `--rules -R21` for every default rule but R21. An unknown id is refused, and so is leaving out a rule another selected rule needs.
- `ck3-save-migrator gamediff <old game> <new game> [--save <save>] [--json <file>]`: what a game update added, removed and changed, definition by definition, and with `--save` which of the removed or changed ones your save uses. Reads only. See `docs/gamediff.md`.
- `ck3-save-migrator soak <save>`: **starts the game**, loads the save, lets it run, closes it through Exit to Desktop, and says whether it exited cleanly or crashed. Your autosaves and mod list are backed up first and put back afterwards, and only one soak runs at a time. See `docs/soak.md`.

## [0.3.14] - 2026-10-28

### Added
- `docs/updating-a-save.md`: the everyday flow on one page, from looking at a save and checking what it needs, through migrating and linting, to loading it, plus what to do when the game updates again and what each exit code means. Linked from the README.

## [0.3.13] - 2026-10-28

### Added
- `ck3-save-migrator check <save>`: what each rule would do to a save, without writing anything: `needed` (with how many edits), `done`, `unknown` (rules written as code, which only running can tell), or `fails` (a patch whose expectation is not met, named with its path; exit code 5).
- `ck3-save-migrator disable <id>` / `enable <id>` / `disabled`: turn a rule off for `--rules all`, kept in a small config file the tool owns (`%APPDATA%\ck3-save-migrator\config.toml` on Windows, `~/.config/ck3-save-migrator/config.toml` elsewhere; `CK3SM_CONFIG` points it elsewhere). A rule named explicitly in `--rules` still runs.

## [0.3.12] - 2026-10-28

### Changed
- The tool's rules now come from the shipped pack of patch files. Five of them (dropping the old "converging" opinion blocks, blank game-rule entries, empty keys, empty modifiers, and setting the version) are plain patch files; the Python code that did the same work is gone. Nothing a player sees changes: the same 19 rules in the same order, and on the founding campaign the migrated save is byte-for-byte the one 0.3.11 wrote.

## [0.3.11] - 2026-10-28

### Added
- Rules as patch files. A patch is a folder with a `patch.toml`. It either edits the save by a path through its structure (delete a key, a value or an entry; rename; set; insert; with simple conditions and `@@variable@@` values filled in at run time), names a Python function, or, for hard cases, runs a separate program over the save. The 19 current rules ship as a pack: five as plain patch files, the other fourteen pointing at their unchanged code. The migration still uses the Python rule list in this version; switching to the pack waits on a proof on a real save.
- `migrate --pack <folder>` (repeatable) applies your own packs after the selected rules, with `--var name=value` and `--vars <file.toml>` for their values. A pack loaded from a folder may not run code (a script or a program) unless you pass `--allow-run`, because that code runs with your permissions.
- A patch that fails (its `expect` not met, or its program exiting with an error) is reported by name and stops the migration: nothing is written, exit code 5.
- `ck3-save-migrator tools list | run | path`: an optional add-on that lists and runs a folder of standalone scripts exactly as they are, each as its own process. Install it with `pip install "ck3-save-migrator[tools]"`; nothing else in the tool needs it.
- Guides: `docs/writing-a-patch.md` and `docs/tools.md`.

## [0.3.10] - 2026-10-28

### Fixed
- A campaign migrated with the new-map transplant crashed every time the player chose Exit to Desktop, with or without mods (the game's own save of the same date did not). The new game reuses some history ids for different people than the old game did: one id belongs to a man born in 923 in 1.20 and to a man born in 725, dead in 779, in 1.8.1. The migration matched people by that id alone, so a vassal contract copied from the new game named the long-dead man as its vassal, and the game crashed tearing that contract down on exit. Two people now count as one only if their lives can be one life: never when the campaign's person died before the other was born, and not when their births are more than 60 years apart under different first names. Otherwise the new game's person is brought in as their own character. The founding campaign has 13 such ids; the migration report lists each one with its reason.

### Added
- `lint` reports as an error any vassal contract whose liege or vassal is dead (the state that crashed the game on exit; the game's own saves have none), and warns about a living courtier whose employer is dead.

## [0.3.9] - 2026-10-27

### Fixed
- When the migration gave a campaign character back the new titles for land 1.20 redrew, the old title was removed but references to it stayed: character variables that remembered a title (the founding campaign has 113, written by the Biography mod: a character's titles and primary title) pointed at a title that no longer existed. They now name the new title that character holds. The report lists them, per old title. References to titles that still exist are never touched.

## [0.3.8] - 2026-10-27

### Fixed
- `lint --game-dir` and the lint that `migrate` runs on its output never ran the check for things left on impassable land, added in 0.3.7: the game folder was not passed through. The 1.8.1 founding campaign now shows its 10 such problems, and its migrated output none.

### Added
- `lint` warns about stored script scopes (the targets of events, schemes, stories, council tasks and variables) that name a character, title, province, artifact or faith the save does not have, and, with `--game-dir`, reports as an error any such scope aimed at a province the new map made impassable. Old saves carry some dangling scopes the game tolerates (the founding campaign: about 500); a new game's save has none. The game's "none" value is not counted.

## [0.3.7] - 2026-10-27

### Fixed
- The migrated save lacked 323 titles a new 1.20 game has at the same date, all of them empty and waiting to be created or earned: the Roman and Indian hegemonies, empires such as Carthage, and the monastic and military orders. The game's own scripts name most of them (restoring the Roman Empire, faction demands, clothing), so those features could not work, and portrait mods logged errors. The new-map transplant now carries every title the new game has, empty as the new game has it; nobody is given a title. The one title the game creates by itself in a migrated campaign (the Knights Hospitaller) is left to it.
- Titles a campaign character held where 1.20 split or redrew the land (on the old eastern edge: Xia, the Ordos, Gansu, Ustyurt) used to go to the new game's rulers, leaving several campaign rulers with nothing. Their holder now keeps the new titles for that land, with the vassals under them; the new game's ruler who loses everything joins his court.
- Handing those titles back left some realms out of step with their vassal contracts: a ruler given his county back with no liege while still bound to one, a new-game ruler's counts left under a duchy he no longer held, and a baron bound to his old count while his barony sat in another man's county. Each now agrees: the ruler takes his contract's liege, the counts take the liege above the lost duchy, and the baron's contract moves to his county's holder.

- The migrated campaign crashed on 1 January 989 once the held titles went back to their holders. 1.20's new map made some 1.8.1 land impassable mountains (in the Ordos), but the save kept what stood there: a castle and a tribal holding with their soldiers, a siege of the castle, an army on it, and two council tasks aimed at it. With its ruler landed again, the game appointed a councillor to one of those tasks at New Year, filed it under the province, and crashed. A new rule (R22, on by default, needs `--game-dir`) clears them: the holding becomes the empty one a new game has, its soldiers and the siege go, the army steps back to where it came from, and the council tasks aim at a province of their ruler's own.

### Added
- `lint` with `--game-dir`: nothing may stand on, or be aimed at, a province the new map made impassable (an error).
- `lint` with `--reference`: every title the reference (a new game at the campaign's date) has must exist in the save. Inside `migrate`, the check runs when the new-map transplant ran.
- `lint` checks that a count or higher under a liege has a vassal contract with that liege (an error), and warns when a baron's contract names someone other than his county's holder, or a domain lists a title someone else holds.
- `lint` checks the save's metadata: every entry has a key (an error; a bare block there makes the game refuse the save).

## [0.3.6] - 2026-10-27

### Fixed
- The New Year crash: the new-map transplant now registers every mercenary company title it carries in the save's runtime title list. The game rejected the unregistered ones at load, destroyed most of them within a year, and then crashed on a company left pointing at a destroyed title. The founding save played through two New Years without it.
- A migrated save could stop the game at a random date (20 March 989 in one run, after 1 January 990 in another) while its memory grew past 100 GB. The 1.8.1 campaign kept six AI war plans that had been created and never run, with a supply limit of 0; 1.20 loads them as they are, and when armies are assigned to one, the AI splits the army stack to fit a supply limit of 0, forever. A new rule (R20) removes those never-run war coordinators, the war plans that name them, and their entries in the characters' AI strategies; the game builds fresh ones for those wars. The founding save now plays past 1003.
- A new rule (R21) drops the recorded liege of dead characters whose liege chain loops (the 1.8.1 campaign had one: two Abbasid caliphs recorded as each other's liege). A ruler who died independent, recorded as his own liege, is left as the game writes him.

### Added
- `lint`: a title's liege chain must end (a title that is its own liege, or a chain that loops, is an error; the game's walk up such a chain never ends).
- `lint`: army checks: an army's map unit, regiments, soldier pools, commander, and the unit's owner must exist and point back; an army with no soldiers is a warning.
- `lint`: AI war state checks: every AI war coordinator must have a war stance and a supply limit above 0, and every war plan and every plan an AI strategy lists must exist (a strategy listing a missing plan crashes the load).

## [0.3.5] - 2026-10-27

### Fixed
- A migrated save could freeze the game a few days into play. When the new-map transplant gave a redrawn county to a baron of the player's family, the county was listed after his barony, so the barony stayed his primary title; when the game later made him independent it set the county as its own liege, and a routine that looks up a title's kingdom then looped forever. The county now becomes his primary title. Found by tracing the frozen game in a debugger; the founding save froze on 8 November 987 and now plays through it.

### Added
- `lint`: a ruler's primary title (the first title of his domain) must be his highest title; any other order is an error.
- `lint`: mercenary company checks: every runtime (`x_`) title must be registered in the save's runtime title list, which the game requires (an unregistered one is rejected at load and destroyed in play); a company's title must exist (a company left pointing at a destroyed title crashes the game's yearly pass, so this check is worth running on the game's own autosaves too); a company title that names its company must name the right one.
- `savediff`, a save-aware comparison library inside the package (`ck3_save_migrator/_vendor/savediff/`), not yet used by any command: it reads a text save's sections, counts each section's entries, reads the keys entries carry, and translates ids between saves. Standard library only, kept liftable into its own package, with tests that it gives the same results as the probe it was lifted from.
- A hand-run checklist for the coming 0.4.0 (`tests/checklists/v0.4.0__Epic__playable-campaign.md`), including the real-campaign steps.

### Known
- The new-map transplant carries mercenary companies without registering their titles in the save's runtime title list; the game then destroys most of those titles within a year and crashes. The fix is proven on a copy of the founding save and goes into the next version.

## [0.3.4] - 2026-10-26

### Changed
- `migrate save.ck3` with no `--rules` now runs the full migration (it used to write an unchanged copy that looked migrated). `--rules all,R14,R15,R16` adds the new-map transplant to it. An empty `--rules` is refused.
- A rule chosen without the rules it depends on is refused before anything is read, and the message names what is missing (for example, the transplant rules need the religion rules, so that copied people's faiths point at something).
- When no rule changes anything (the save is already migrated, or nothing matched), nothing is written and the tool says so; `--force` does not change that. Migrating a migrated save is therefore safe.
- `--bump-version` is deprecated and does nothing: the version bump is part of the default rules.

### Fixed
- `--force` never overwrites the input save, also when the output path is a second name for it (a hard link, a junction or a mapped drive).
- Migrating an already-migrated save with the map rules (R15) used to undo part of the first migration: it renamed two baronies back and removed baronies that had already moved to their 1.20 place. A save that is already at the current version now leaves R15 nothing to do.
- Migrating an already migrated save no longer adds the new regions' situations a second time (China's dynastic cycle and the others, with their regions and groups).
- Titles left without a de jure parent, because the title above them in 1.8.1 is gone, get the parent 1.20's map gives them (22 on the founding campaign).
- `lint` reports characters carrying 1.20 rite numbers in a save that has no rites database, instead of skipping the religion checks there.

## [0.3.3] - 2026-10-26

### Fixed
- Where 1.20 drew a new county around baronies your campaign held, that county now goes to your campaign rather than staying with the ruler 1.20's history gave it. A baron of the player's family (the player's house or dynasty, or a spouse's) is promoted to count of it; otherwise the count who held those baronies in your campaign takes the new county, and his barons stay his vassals. Barons whom 1.20's history put in the county keep their baronies, as vassals of the new count.
- The ruler who loses the county keeps the rest of his lands; one left with nothing joins the new count's court.
- A baron whose barony is the capital of the new county, when someone else becomes its count, gives the barony to the new count and joins his court (a county's holder always holds its capital, and none of these counties has a built barony free). Each such case is listed in the report.
- On the founding campaign, the game's own load now moves only the baronies the report names (6, down from 29).

### Added
- The transplant's report has a row for every barony it settles: the old county and its count, the new county, who held it and who holds it now, and what happened to the baron.

## [0.3.2] - 2026-10-26

### Fixed
- 1.20 redrew county borders, so 194 of the founding campaign's baronies now belong to a different county than in 1.8.1. The game used to re-seat each one under its new county on load and give it to that county's holder, or to no one. A moved barony now belongs to its 1.20 county and its baron keeps it, as a vassal of the new county's holder.
- What the game's own rules will not allow is now listed in the report, with the reason, instead of disappearing on load: a barony whose count also holds land outside its new county (one person cannot have two lieges), a barony that is the capital of its new county (a county's holder always holds its capital), and a new barony of a copied ruler inside one of your counties, which goes to your count. On the founding campaign, the baronies that still change hands on load are exactly the ones the report lists.
- New-map baronies on provinces the old map had left empty used to lose their holders on load; they now arrive with their 1.20 holding, buildings and garrison. Provinces of your own that your campaign never built stay as they were and are counted in the report.
- A previous release note said the campaign's mercenary leaders had no government; that was a measuring error, and they do.

### Added
- The transplant's report names every barony it re-parents or leaves to the game, and counts the empty provinces it fills.

## [0.3.1] - 2026-10-26

### Fixed
- A named history id (`han_1176=5552`) was read as the number inside it, so 2,460 of the reference's history ids were lost or overwritten and 583 character matches the new-map transplant should have made were missed. History ids are now read whole.
- Every county the transplant brings in now gets its county record (culture, faith or rite, development), the record the game reads for epidemics, buildings and tournaments. Without it a migrated save filled the game's error log with "culture trigger [Failed context switch]" within a minute of play. The count now equals a fresh 1.20 game's. A county renamed by the map matching keeps its record under the new name; a removed county's record is dropped.
- `lint` reports a held county with no county record.
- `-v` and `-q` count the same whether they come before or after the command.
- A copied ruler's men-at-arms come with them (433 regiments on the founding campaign), and the new regions get the mercenary companies a fresh 1.20 game has (167, with their titles and regiments). A copied title whose runtime name the campaign already uses is renumbered so no name points at two titles.
- The copied cultures, history dynasties and history houses are added to the game's start-of-game lists, and the copied coats of arms keep their names; a name the campaign already has keeps the campaign's coat.
- `lint` warns when a copied culture is missing from the game's list of cultures.
- The version the tool reports is now 0.3.1; the first 0.3.1 tag pointed at a tree that still said 0.3.0.

### Added
- The new map regions, opt-in and still in progress: `--rules R14,R16` brings the lands, provinces and people that 1.20 added after your save's version (East and Southeast Asia, Tibet, Japan, ...) in from a save written by 1.20 at your campaign's date (`--reference`). R14 takes the titles and provinces your save has never had; R16 takes their rulers, courts and close families, with their houses, cultures and the objects they own; a write step (R17) runs after them by itself. Without them, 1.20 leaves those titles unheld and hands them to the player. Not yet part of `--rules all`.
- Every object copied in gets a new number that cannot clash with anything in your save, while everything it points at keeps pointing at the right thing. The game numbers its objects by slot, and the copied ones take free slots above your save's own. Where your save already has the same thing (a title, a culture, a dynasty, a historical character), the copy points at yours instead of bringing a second one. Links to things that are not brought along are removed rather than left pointing at nothing.
- Your campaign's own titles keep their structure. A new title is added under an existing one where 1.20's map puts it there, and nothing of your realm is given to a copied ruler.
- `lint` reports two objects of the same kind sharing a number, which the game cannot load.
- Tried on the founding 1.8.1 campaign: one copied kingdom loads and plays two months with no new kind of error and no new object taking a copied object's place; the same copy without the renumbering crashes the game on load, as it should; the whole new map (about 5,700 titles, 3,600 provinces and 6,700 people) reaches the map.
- Titles your save has that 1.20 removed or moved (R15, with `--old-game-dir`, the game folder of the version your save was made with): each is matched to what 1.20 calls the same land. Where the match is exact, your title takes the 1.20 name and stays with its holder; where 1.20 split or redrew the land, the 1.20 titles and their rulers take it, and every case is listed in the report with what happened to it. Ten baronies that 1.20 moved to another province keep their place on the map and take the name 1.20 gives that place.
- The new regions now arrive complete: guests at their courts, the relations and opinions among their people, their queued events, every culture 1.20 added, and China's situations (the dynastic cycle). A ruler of 1.20's history whose land your campaign already holds comes in without land, at the court of the one who holds it.
- Holy sites of the new regions (Angkor, Borobudur, Samarkand, ...) are attached to their places again once those places exist.
- The 1.20 monastic orders that hold lands in the old world are added as the new version has them, and listed as expansion content; `--no-expansion-orders` leaves them out.
- `lint` checks the title tree as the game does (unique names; a barony inside its own county; a county's capital barony with a county above it) and that every vassal contract names both people. Its count of rejected `localization_key` fields now matches the game's.

### Changed
- Large saves migrate much faster: finding a section no longer reads the whole save again each time (a full migration of the founding campaign in both religion shapes went from 11 to 7 minutes).

## [0.3.0] - 2026-10-25

### Added
- `lint <save>`: checks a save before you load it and reports what the game will still complain about. Findings come in four kinds:
  - **errors**: something the game reads by number is broken (a brace that does not close, a faith or rite that points nowhere, a character without a rite). The migration rules write these, so an error means a rule did not finish its job.
  - **warnings**: links the migration does not write that point at nothing (a spouse who is no longer in the save, a county without a culture). Old saves often carry some of these already.
  - **what the game will log**: each kind of error 1.20 writes to its error log when it reads the save (portrait DNA of the wrong length, settings it no longer accepts, references to modifiers, perks or events it no longer has, titles it no longer defines, dynasty names it cannot find), with a predicted number of lines and examples. Cultures the game's own scripts ask for but the save lacks are listed by name.
  - **unknown names**: setting names that neither the game nor the save's mods know.
- `migrate` now runs the same checks on every output by default and prints them. It writes them next to the output as `<name>.lint.json` and adds them to `--report`. `--no-lint` skips the checks.
- `--lint-mods save|none` (on `migrate`) and `--mods save|none` (on `lint`): whether the checks assume the save's own Workshop mods will be active when it loads (the default, for those installed) or a load with no mods. Mods the save lists that are not installed are named, and the report records which game folder, reference save and mod folders the checks used.
- Every finding is described in plain words first; for what the game will log, the game's own log wording follows, so it can be found in the game's error log.
- Exit code 4: the checks found an error. `migrate` still writes the output so it can be inspected.

### Changed
- The test suite no longer finds the real game install or the project's reference save by itself; a test that needs one names it. `CK3_GAME_DIR=none` and `CK3_REFERENCE_SAVE=none` now turn the automatic search off for anyone, the same as `--reference none`.
- A game folder named with `--game-dir` or `CK3_GAME_DIR` that is not the game's `game` folder is now refused with a message naming what was expected, instead of being silently replaced by the installed game.
- The README's version badge now follows the repository's latest tag by itself.
- Package metadata: author name, keywords, a games classifier and a link to this changelog.

## [0.2.1] - 2026-10-25

### Fixed
- Writing a migrated save no longer fails at random on Windows with "Access is denied" when another program (an antivirus scanner or the search indexer) briefly holds the output file: the final step that puts the finished file in place is retried for up to about two seconds before giving up with the original error.

## [0.2.0] - 2026-10-24

The first working version: a save written by Crusader Kings III 1.8 can be rewritten so that 1.20 loads it.

### Added
- `inspect <save>`: shows a save's header, its metadata block and the files inside its zip.
- `migrate <save>`: reads a save and writes a migrated copy. The input is never modified: the output may not be the input file, an existing output is refused unless `--force` is given, and the written file is re-read and verified before it replaces anything. These refusals, and a missing output folder, are reported before any migration work starts.
- `migrate --rules all` brings a 1.8-era save forward to 1.20. It:
  - removes entries the 1.20 game rejects when loading: `converging` blocks inside temporary opinions, empty entries in the game-rule settings, entries with an empty key, and modifiers with an empty name;
  - moves each title's name, adjective, prefix and article into the block where 1.20 reads them;
  - re-encodes relationship flags to the width 1.20 expects;
  - sets the save's version fields to the target version;
  - rebuilds religion from a reference save written by the target game version (faiths, rites, holy sites, religious organizations), translating titles and cultures by name to the save's own numbering;
  - points every character, county and holy order at the matching 1.20 rite instead of an old faith, and updates script variables that refer to a faith or religion;
  - keeps Catholicism and Orthodoxy as independent faiths, each with its religious head carried over; when two old faiths would hand the same new faith different heads, the first is kept and the other is reported;
  - carries a player-made custom faith across, either as a faith of its own or as a rite of the faith its template now belongs to, with its doctrines, fervor, religious head, holy sites, founder (when that character is still in the save) and dated history, wherever 1.20 has a place for each;
  - gives characters with no recorded faith their house head's rite, falling back to the dynasty head, then the employer, then the player;
  - reports titles the current game no longer defines.
- `migrate` options:
  - `--reference <save>`: the target-version save the religion rebuild copies from. The default is `$CK3_REFERENCE_SAVE`; `--reference none` skips the rebuild.
  - `--wos-shape faith|rite|both`: how a custom faith is carried. `both` (the default) writes two outputs, `<name>__wos-faith` and `<name>__wos-rite`; a save without a custom faith gets a single output under the plain name.
  - `--report <file.json>`: counts for every rule, what was dropped and why, and the assumptions made.
  - `--dry-run`: build and verify the result in memory and write nothing.
  - `--portraits-version`, `--game-dir`, `--recompress`, `-o/--output`.
  - Without `--rules`, `migrate` applies no rules and writes an unchanged copy.
- `rules`: lists the migration rules, with the game versions each one applies to.

### Known limits
- The regions 1.20's map rework changed are not yet transplanted; holy sites whose barony no longer exists are dropped and listed in the report.
- Cultures 1.20 no longer defines, portrait genes added by mods, and mod content in general are not handled yet. A migrated save loads, but these produce errors in the game's error log, and characters may not look as they did.
- Tested on one campaign, 1.8.1 to 1.20.1.2. The religion rebuild needs a save from the target game version.

## [0.1.0] - 2026-10-24

### Added
- The project's structure, from git-repokit.

[Unreleased]: https://github.com/djdarcy/ck3-save-updater/compare/v0.6.202...HEAD
[0.6.202]: https://github.com/djdarcy/ck3-save-updater/compare/v0.6.201...v0.6.202
[0.6.201]: https://github.com/djdarcy/ck3-save-updater/compare/v0.6.200...v0.6.201
[0.6.200]: https://github.com/djdarcy/ck3-save-updater/compare/v0.6.199...v0.6.200
[0.6.199]: https://github.com/djdarcy/ck3-save-updater/compare/v0.6.198...v0.6.199
[0.6.198]: https://github.com/djdarcy/ck3-save-updater/compare/v0.6.197...v0.6.198
[0.6.197]: https://github.com/djdarcy/ck3-save-updater/compare/v0.6.196...v0.6.197
[0.6.196]: https://github.com/djdarcy/ck3-save-updater/compare/v0.6.195...v0.6.196
[0.6.195]: https://github.com/djdarcy/ck3-save-updater/compare/v0.6.194...v0.6.195
[0.6.194]: https://github.com/djdarcy/ck3-save-updater/compare/v0.6.193...v0.6.194
[0.6.193]: https://github.com/djdarcy/ck3-save-updater/compare/v0.6.192...v0.6.193
[0.6.192]: https://github.com/djdarcy/ck3-save-updater/compare/v0.6.191...v0.6.192
[0.6.191]: https://github.com/djdarcy/ck3-save-updater/compare/v0.6.190...v0.6.191
[0.6.190]: https://github.com/djdarcy/ck3-save-updater/compare/v0.6.189...v0.6.190
[0.6.189]: https://github.com/djdarcy/ck3-save-updater/compare/v0.6.188...v0.6.189
[0.6.188]: https://github.com/djdarcy/ck3-save-updater/compare/v0.6.187...v0.6.188
[0.6.187]: https://github.com/djdarcy/ck3-save-updater/compare/v0.6.186...v0.6.187
[0.6.186]: https://github.com/djdarcy/ck3-save-updater/compare/v0.6.185...v0.6.186
[0.6.185]: https://github.com/djdarcy/ck3-save-updater/compare/v0.6.184...v0.6.185
[0.6.184]: https://github.com/djdarcy/ck3-save-updater/compare/v0.6.183...v0.6.184
[0.6.183]: https://github.com/djdarcy/ck3-save-updater/compare/v0.6.182...v0.6.183
[0.6.182]: https://github.com/djdarcy/ck3-save-updater/compare/v0.6.181...v0.6.182
[0.6.181]: https://github.com/djdarcy/ck3-save-updater/compare/v0.6.180...v0.6.181
[0.6.180]: https://github.com/djdarcy/ck3-save-updater/compare/v0.6.179...v0.6.180
[0.6.179]: https://github.com/djdarcy/ck3-save-updater/compare/v0.6.178...v0.6.179
[0.6.178]: https://github.com/djdarcy/ck3-save-updater/compare/v0.6.177...v0.6.178
[0.6.177]: https://github.com/djdarcy/ck3-save-updater/compare/v0.6.176...v0.6.177
[0.6.176]: https://github.com/djdarcy/ck3-save-updater/compare/v0.6.175...v0.6.176
[0.6.175]: https://github.com/djdarcy/ck3-save-updater/compare/v0.6.174...v0.6.175
[0.6.174]: https://github.com/djdarcy/ck3-save-updater/compare/v0.6.173...v0.6.174
[0.6.173]: https://github.com/djdarcy/ck3-save-updater/compare/v0.6.172...v0.6.173
[0.6.172]: https://github.com/djdarcy/ck3-save-updater/compare/v0.6.171...v0.6.172
[0.6.171]: https://github.com/djdarcy/ck3-save-updater/compare/v0.6.170...v0.6.171
[0.6.170]: https://github.com/djdarcy/ck3-save-updater/compare/v0.6.169...v0.6.170
[0.6.169]: https://github.com/djdarcy/ck3-save-updater/compare/v0.6.168...v0.6.169
[0.6.168]: https://github.com/djdarcy/ck3-save-updater/compare/v0.6.167...v0.6.168
[0.6.167]: https://github.com/djdarcy/ck3-save-updater/compare/v0.6.166...v0.6.167
[0.6.166]: https://github.com/djdarcy/ck3-save-updater/compare/v0.6.165...v0.6.166
[0.6.165]: https://github.com/djdarcy/ck3-save-updater/compare/v0.6.164...v0.6.165
[0.6.164]: https://github.com/djdarcy/ck3-save-updater/compare/v0.6.163...v0.6.164
[0.6.163]: https://github.com/djdarcy/ck3-save-updater/compare/v0.6.162...v0.6.163
[0.6.162]: https://github.com/djdarcy/ck3-save-updater/compare/v0.6.161...v0.6.162
[0.6.161]: https://github.com/djdarcy/ck3-save-updater/compare/v0.6.160...v0.6.161
[0.6.160]: https://github.com/djdarcy/ck3-save-updater/compare/v0.6.159...v0.6.160
[0.6.159]: https://github.com/djdarcy/ck3-save-updater/compare/v0.6.158...v0.6.159
[0.6.158]: https://github.com/djdarcy/ck3-save-updater/compare/v0.6.157...v0.6.158
[0.6.157]: https://github.com/djdarcy/ck3-save-updater/compare/v0.6.156...v0.6.157
[0.6.156]: https://github.com/djdarcy/ck3-save-updater/compare/v0.6.155...v0.6.156
[0.6.155]: https://github.com/djdarcy/ck3-save-updater/compare/v0.6.154...v0.6.155
[0.6.154]: https://github.com/djdarcy/ck3-save-updater/compare/v0.6.153...v0.6.154
[0.6.153]: https://github.com/djdarcy/ck3-save-updater/compare/v0.6.152...v0.6.153
[0.6.152]: https://github.com/djdarcy/ck3-save-updater/compare/v0.6.151...v0.6.152
[0.6.151]: https://github.com/djdarcy/ck3-save-updater/compare/v0.6.150...v0.6.151
[0.6.150]: https://github.com/djdarcy/ck3-save-updater/compare/v0.6.149...v0.6.150
[0.6.149]: https://github.com/djdarcy/ck3-save-updater/compare/v0.6.148...v0.6.149
[0.6.148]: https://github.com/djdarcy/ck3-save-updater/compare/v0.6.147...v0.6.148
[0.6.147]: https://github.com/djdarcy/ck3-save-updater/compare/v0.6.146...v0.6.147
[0.6.146]: https://github.com/djdarcy/ck3-save-updater/compare/v0.6.145...v0.6.146
[0.6.145]: https://github.com/djdarcy/ck3-save-updater/compare/v0.6.144...v0.6.145
[0.6.144]: https://github.com/djdarcy/ck3-save-updater/compare/v0.6.143...v0.6.144
[0.6.143]: https://github.com/djdarcy/ck3-save-updater/compare/v0.6.142...v0.6.143
[0.6.142]: https://github.com/djdarcy/ck3-save-updater/compare/v0.6.141...v0.6.142
[0.6.141]: https://github.com/djdarcy/ck3-save-updater/compare/v0.6.140...v0.6.141
[0.6.140]: https://github.com/djdarcy/ck3-save-updater/compare/v0.6.139...v0.6.140
[0.6.139]: https://github.com/djdarcy/ck3-save-updater/compare/v0.6.138...v0.6.139
[0.6.138]: https://github.com/djdarcy/ck3-save-updater/compare/v0.6.137...v0.6.138
[0.6.137]: https://github.com/djdarcy/ck3-save-updater/compare/v0.6.136...v0.6.137
[0.6.136]: https://github.com/djdarcy/ck3-save-updater/compare/v0.6.135...v0.6.136
[0.6.135]: https://github.com/djdarcy/ck3-save-updater/compare/v0.6.134...v0.6.135
[0.6.134]: https://github.com/djdarcy/ck3-save-updater/compare/v0.6.133...v0.6.134
[0.6.133]: https://github.com/djdarcy/ck3-save-updater/compare/v0.6.132...v0.6.133
[0.6.132]: https://github.com/djdarcy/ck3-save-updater/compare/v0.6.131...v0.6.132
[0.6.131]: https://github.com/djdarcy/ck3-save-updater/compare/v0.6.130...v0.6.131
[0.6.130]: https://github.com/djdarcy/ck3-save-updater/compare/v0.6.129...v0.6.130
[0.6.129]: https://github.com/djdarcy/ck3-save-updater/compare/v0.6.128...v0.6.129
[0.6.128]: https://github.com/djdarcy/ck3-save-updater/compare/v0.6.127...v0.6.128
[0.6.127]: https://github.com/djdarcy/ck3-save-updater/compare/v0.6.126...v0.6.127
[0.6.126]: https://github.com/djdarcy/ck3-save-updater/compare/v0.6.125...v0.6.126
[0.6.125]: https://github.com/djdarcy/ck3-save-updater/compare/v0.6.124...v0.6.125
[0.6.124]: https://github.com/djdarcy/ck3-save-updater/compare/v0.6.123...v0.6.124
[0.6.121]: https://github.com/djdarcy/ck3-save-updater/compare/v0.6.120...v0.6.121
[0.6.120]: https://github.com/djdarcy/ck3-save-updater/compare/v0.6.119...v0.6.120
[0.6.119]: https://github.com/djdarcy/ck3-save-updater/compare/v0.6.118...v0.6.119
[0.6.118]: https://github.com/djdarcy/ck3-save-updater/compare/v0.6.117...v0.6.118
[0.6.117]: https://github.com/djdarcy/ck3-save-updater/compare/v0.6.116...v0.6.117
[0.6.116]: https://github.com/djdarcy/ck3-save-updater/compare/v0.6.115...v0.6.116
[0.6.115]: https://github.com/djdarcy/ck3-save-updater/compare/v0.6.114...v0.6.115
[0.6.114]: https://github.com/djdarcy/ck3-save-updater/compare/v0.6.113...v0.6.114
[0.6.113]: https://github.com/djdarcy/ck3-save-updater/compare/v0.6.112...v0.6.113
[0.6.112]: https://github.com/djdarcy/ck3-save-updater/compare/v0.6.111...v0.6.112
[0.6.111]: https://github.com/djdarcy/ck3-save-updater/compare/v0.6.110...v0.6.111
[0.6.110]: https://github.com/djdarcy/ck3-save-updater/compare/v0.6.109...v0.6.110
[0.6.109]: https://github.com/djdarcy/ck3-save-updater/compare/v0.6.108...v0.6.109
[0.6.108]: https://github.com/djdarcy/ck3-save-updater/compare/v0.6.107...v0.6.108
[0.6.107]: https://github.com/djdarcy/ck3-save-updater/compare/v0.6.106...v0.6.107
[0.6.106]: https://github.com/djdarcy/ck3-save-updater/compare/v0.6.105...v0.6.106
[0.6.105]: https://github.com/djdarcy/ck3-save-updater/compare/v0.6.104...v0.6.105
[0.6.104]: https://github.com/djdarcy/ck3-save-updater/compare/v0.6.103...v0.6.104
[0.6.103]: https://github.com/djdarcy/ck3-save-updater/compare/v0.6.102...v0.6.103
[0.6.102]: https://github.com/djdarcy/ck3-save-updater/compare/v0.6.101...v0.6.102
[0.6.101]: https://github.com/djdarcy/ck3-save-updater/compare/v0.6.100...v0.6.101
[0.6.100]: https://github.com/djdarcy/ck3-save-updater/compare/v0.6.99...v0.6.100
[0.6.99]: https://github.com/djdarcy/ck3-save-updater/compare/v0.6.98...v0.6.99
[0.6.98]: https://github.com/djdarcy/ck3-save-updater/compare/v0.6.97...v0.6.98
[0.6.97]: https://github.com/djdarcy/ck3-save-updater/compare/v0.6.96...v0.6.97
[0.6.96]: https://github.com/djdarcy/ck3-save-updater/compare/v0.6.95...v0.6.96
[0.6.95]: https://github.com/djdarcy/ck3-save-updater/compare/v0.6.94...v0.6.95
[0.6.94]: https://github.com/djdarcy/ck3-save-updater/compare/v0.6.93...v0.6.94
[0.6.93]: https://github.com/djdarcy/ck3-save-updater/compare/v0.6.92...v0.6.93
[0.6.92]: https://github.com/djdarcy/ck3-save-updater/compare/v0.6.91...v0.6.92
[0.6.91]: https://github.com/djdarcy/ck3-save-updater/compare/v0.6.90...v0.6.91
[0.6.90]: https://github.com/djdarcy/ck3-save-updater/compare/v0.6.89...v0.6.90
[0.6.89]: https://github.com/djdarcy/ck3-save-updater/compare/v0.6.88...v0.6.89
[0.6.88]: https://github.com/djdarcy/ck3-save-updater/compare/v0.6.87...v0.6.88
[0.6.87]: https://github.com/djdarcy/ck3-save-updater/compare/v0.6.86...v0.6.87
[0.6.86]: https://github.com/djdarcy/ck3-save-updater/compare/v0.6.85...v0.6.86
[0.6.85]: https://github.com/djdarcy/ck3-save-updater/compare/v0.6.84...v0.6.85
[0.6.84]: https://github.com/djdarcy/ck3-save-updater/compare/v0.6.83...v0.6.84
[0.6.83]: https://github.com/djdarcy/ck3-save-updater/compare/v0.6.82...v0.6.83
[0.6.82]: https://github.com/djdarcy/ck3-save-updater/compare/v0.6.81...v0.6.82
[0.6.81]: https://github.com/djdarcy/ck3-save-updater/compare/v0.6.80...v0.6.81
[0.6.80]: https://github.com/djdarcy/ck3-save-updater/compare/v0.6.79...v0.6.80
[0.6.79]: https://github.com/djdarcy/ck3-save-updater/compare/v0.6.78...v0.6.79
[0.6.78]: https://github.com/djdarcy/ck3-save-updater/compare/v0.6.77...v0.6.78
[0.6.77]: https://github.com/djdarcy/ck3-save-updater/compare/v0.6.76...v0.6.77
[0.6.76]: https://github.com/djdarcy/ck3-save-updater/compare/v0.6.75...v0.6.76
[0.6.75]: https://github.com/djdarcy/ck3-save-updater/compare/v0.6.74...v0.6.75
[0.6.74]: https://github.com/djdarcy/ck3-save-updater/compare/v0.6.73...v0.6.74
[0.6.73]: https://github.com/djdarcy/ck3-save-updater/compare/v0.6.72...v0.6.73
[0.6.72]: https://github.com/djdarcy/ck3-save-updater/compare/v0.6.71...v0.6.72
[0.6.71]: https://github.com/djdarcy/ck3-save-updater/compare/v0.6.70...v0.6.71
[0.6.70]: https://github.com/djdarcy/ck3-save-updater/compare/v0.6.69...v0.6.70
[0.6.69]: https://github.com/djdarcy/ck3-save-updater/compare/v0.6.68...v0.6.69
[0.6.68]: https://github.com/djdarcy/ck3-save-updater/compare/v0.6.67...v0.6.68
[0.6.67]: https://github.com/djdarcy/ck3-save-updater/compare/v0.6.66...v0.6.67
[0.6.66]: https://github.com/djdarcy/ck3-save-updater/compare/v0.6.65...v0.6.66
[0.6.65]: https://github.com/djdarcy/ck3-save-updater/compare/v0.6.64...v0.6.65
[0.6.64]: https://github.com/djdarcy/ck3-save-updater/compare/v0.6.63...v0.6.64
[0.6.63]: https://github.com/djdarcy/ck3-save-updater/compare/v0.6.62...v0.6.63
[0.6.62]: https://github.com/djdarcy/ck3-save-updater/compare/v0.6.61...v0.6.62
[0.6.61]: https://github.com/djdarcy/ck3-save-updater/compare/v0.6.60...v0.6.61
[0.6.60]: https://github.com/djdarcy/ck3-save-updater/compare/v0.6.59...v0.6.60
[0.6.59]: https://github.com/djdarcy/ck3-save-updater/compare/v0.6.58...v0.6.59
[0.6.58]: https://github.com/djdarcy/ck3-save-updater/compare/v0.6.57...v0.6.58
[0.6.57]: https://github.com/djdarcy/ck3-save-updater/compare/v0.6.56...v0.6.57
[0.6.56]: https://github.com/djdarcy/ck3-save-updater/compare/v0.6.55...v0.6.56
[0.6.55]: https://github.com/djdarcy/ck3-save-updater/compare/v0.6.54...v0.6.55
[0.6.54]: https://github.com/djdarcy/ck3-save-updater/compare/v0.6.53...v0.6.54
[0.6.53]: https://github.com/djdarcy/ck3-save-updater/compare/v0.6.52...v0.6.53
[0.6.52]: https://github.com/djdarcy/ck3-save-updater/compare/v0.6.51...v0.6.52
[0.6.51]: https://github.com/djdarcy/ck3-save-updater/compare/v0.6.50...v0.6.51
[0.6.50]: https://github.com/djdarcy/ck3-save-updater/compare/v0.6.49...v0.6.50
[0.6.49]: https://github.com/djdarcy/ck3-save-updater/compare/v0.6.48...v0.6.49
[0.6.48]: https://github.com/djdarcy/ck3-save-updater/compare/v0.6.47...v0.6.48
[0.6.47]: https://github.com/djdarcy/ck3-save-updater/compare/v0.6.46...v0.6.47
[0.6.46]: https://github.com/djdarcy/ck3-save-updater/compare/v0.6.45...v0.6.46
[0.6.45]: https://github.com/djdarcy/ck3-save-updater/compare/v0.6.44...v0.6.45
[0.6.44]: https://github.com/djdarcy/ck3-save-updater/compare/v0.6.43...v0.6.44
[0.6.43]: https://github.com/djdarcy/ck3-save-updater/compare/v0.6.42...v0.6.43
[0.6.42]: https://github.com/djdarcy/ck3-save-updater/compare/v0.6.41...v0.6.42
[0.6.41]: https://github.com/djdarcy/ck3-save-updater/compare/v0.6.40...v0.6.41
[0.6.40]: https://github.com/djdarcy/ck3-save-updater/compare/v0.6.39...v0.6.40
[0.6.39]: https://github.com/djdarcy/ck3-save-updater/compare/v0.6.38...v0.6.39
[0.6.38]: https://github.com/djdarcy/ck3-save-updater/compare/v0.6.37...v0.6.38
[0.6.37]: https://github.com/djdarcy/ck3-save-updater/compare/v0.6.36...v0.6.37
[0.6.36]: https://github.com/djdarcy/ck3-save-updater/compare/v0.6.35...v0.6.36
[0.6.35]: https://github.com/djdarcy/ck3-save-updater/compare/v0.6.34...v0.6.35
[0.6.34]: https://github.com/djdarcy/ck3-save-updater/compare/v0.6.33...v0.6.34
[0.6.33]: https://github.com/djdarcy/ck3-save-updater/compare/v0.6.32...v0.6.33
[0.6.32]: https://github.com/djdarcy/ck3-save-updater/compare/v0.6.31...v0.6.32
[0.6.31]: https://github.com/djdarcy/ck3-save-updater/compare/v0.6.30...v0.6.31
[0.6.30]: https://github.com/djdarcy/ck3-save-updater/compare/v0.6.29...v0.6.30
[0.6.29]: https://github.com/djdarcy/ck3-save-updater/compare/v0.6.28...v0.6.29
[0.6.28]: https://github.com/djdarcy/ck3-save-updater/compare/v0.6.27...v0.6.28
[0.6.27]: https://github.com/djdarcy/ck3-save-updater/compare/v0.6.26...v0.6.27
[0.6.26]: https://github.com/djdarcy/ck3-save-updater/compare/v0.6.25...v0.6.26
[0.6.25]: https://github.com/djdarcy/ck3-save-updater/compare/v0.6.24...v0.6.25
[0.6.24]: https://github.com/djdarcy/ck3-save-updater/compare/v0.6.23...v0.6.24
[0.6.23]: https://github.com/djdarcy/ck3-save-updater/compare/v0.6.22...v0.6.23
[0.6.22]: https://github.com/djdarcy/ck3-save-updater/compare/v0.6.21...v0.6.22
[0.6.21]: https://github.com/djdarcy/ck3-save-updater/compare/v0.6.20...v0.6.21
[0.6.20]: https://github.com/djdarcy/ck3-save-updater/compare/v0.6.19...v0.6.20
[0.6.19]: https://github.com/djdarcy/ck3-save-updater/compare/v0.6.18...v0.6.19
[0.6.18]: https://github.com/djdarcy/ck3-save-updater/compare/v0.6.17...v0.6.18
[0.6.17]: https://github.com/djdarcy/ck3-save-updater/compare/v0.6.16...v0.6.17
[0.6.16]: https://github.com/djdarcy/ck3-save-updater/compare/v0.6.15...v0.6.16
[0.6.15]: https://github.com/djdarcy/ck3-save-updater/compare/v0.6.14...v0.6.15
[0.6.14]: https://github.com/djdarcy/ck3-save-updater/compare/v0.6.13...v0.6.14
[0.6.13]: https://github.com/djdarcy/ck3-save-updater/compare/v0.6.12...v0.6.13
[0.6.12]: https://github.com/djdarcy/ck3-save-updater/compare/v0.6.11...v0.6.12
[0.6.11]: https://github.com/djdarcy/ck3-save-updater/compare/v0.6.10...v0.6.11
[0.6.10]: https://github.com/djdarcy/ck3-save-updater/compare/v0.6.9...v0.6.10
[0.6.9]: https://github.com/djdarcy/ck3-save-updater/compare/v0.6.8...v0.6.9
[0.6.8]: https://github.com/djdarcy/ck3-save-updater/compare/v0.6.7...v0.6.8
[0.6.7]: https://github.com/djdarcy/ck3-save-updater/compare/v0.6.6...v0.6.7
[0.6.6]: https://github.com/djdarcy/ck3-save-updater/compare/v0.6.5...v0.6.6
[0.6.5]: https://github.com/djdarcy/ck3-save-updater/compare/v0.6.4...v0.6.5
[0.6.4]: https://github.com/djdarcy/ck3-save-updater/compare/v0.6.3...v0.6.4
[0.6.3]: https://github.com/djdarcy/ck3-save-updater/compare/v0.6.2...v0.6.3
[0.6.2]: https://github.com/djdarcy/ck3-save-updater/compare/v0.6.1...v0.6.2
[0.6.1]: https://github.com/djdarcy/ck3-save-updater/compare/v0.6.0...v0.6.1
[0.6.0]: https://github.com/djdarcy/ck3-save-updater/compare/v0.5.39...v0.6.0
[0.5.39]: https://github.com/djdarcy/ck3-save-updater/compare/v0.5.38...v0.5.39
[0.5.38]: https://github.com/djdarcy/ck3-save-updater/compare/v0.5.37...v0.5.38
[0.5.37]: https://github.com/djdarcy/ck3-save-updater/compare/v0.5.36...v0.5.37
[0.5.36]: https://github.com/djdarcy/ck3-save-updater/compare/v0.5.35...v0.5.36
[0.5.35]: https://github.com/djdarcy/ck3-save-updater/compare/v0.5.34...v0.5.35
[0.5.34]: https://github.com/djdarcy/ck3-save-updater/compare/v0.5.33...v0.5.34
[0.5.33]: https://github.com/djdarcy/ck3-save-updater/compare/v0.5.32...v0.5.33
[0.5.32]: https://github.com/djdarcy/ck3-save-updater/compare/v0.5.31...v0.5.32
[0.5.31]: https://github.com/djdarcy/ck3-save-updater/compare/v0.5.30...v0.5.31
[0.5.30]: https://github.com/djdarcy/ck3-save-updater/compare/v0.5.29...v0.5.30
[0.5.29]: https://github.com/djdarcy/ck3-save-updater/compare/v0.5.28...v0.5.29
[0.5.28]: https://github.com/djdarcy/ck3-save-updater/compare/v0.5.27...v0.5.28
[0.5.27]: https://github.com/djdarcy/ck3-save-updater/compare/v0.5.26...v0.5.27
[0.5.26]: https://github.com/djdarcy/ck3-save-updater/compare/v0.5.25...v0.5.26
[0.5.25]: https://github.com/djdarcy/ck3-save-updater/compare/v0.5.24...v0.5.25
[0.5.24]: https://github.com/djdarcy/ck3-save-updater/compare/v0.5.23...v0.5.24
[0.5.23]: https://github.com/djdarcy/ck3-save-updater/compare/v0.5.22...v0.5.23
[0.5.22]: https://github.com/djdarcy/ck3-save-updater/compare/v0.5.21...v0.5.22
[0.5.21]: https://github.com/djdarcy/ck3-save-updater/compare/v0.5.20...v0.5.21
[0.5.20]: https://github.com/djdarcy/ck3-save-updater/compare/v0.5.19...v0.5.20
[0.5.19]: https://github.com/djdarcy/ck3-save-updater/compare/v0.5.18...v0.5.19
[0.5.18]: https://github.com/djdarcy/ck3-save-updater/compare/v0.5.17...v0.5.18
[0.5.17]: https://github.com/djdarcy/ck3-save-updater/compare/v0.5.16...v0.5.17
[0.5.16]: https://github.com/djdarcy/ck3-save-updater/compare/v0.5.15...v0.5.16
[0.5.15]: https://github.com/djdarcy/ck3-save-updater/compare/v0.5.14...v0.5.15
[0.5.14]: https://github.com/djdarcy/ck3-save-updater/compare/v0.5.13...v0.5.14
[0.5.13]: https://github.com/djdarcy/ck3-save-updater/compare/v0.5.12...v0.5.13
[0.5.12]: https://github.com/djdarcy/ck3-save-updater/compare/v0.5.11...v0.5.12
[0.5.11]: https://github.com/djdarcy/ck3-save-updater/compare/v0.5.10...v0.5.11
[0.5.10]: https://github.com/djdarcy/ck3-save-updater/compare/v0.5.9...v0.5.10
[0.5.9]: https://github.com/djdarcy/ck3-save-updater/compare/v0.5.8...v0.5.9
[0.5.8]: https://github.com/djdarcy/ck3-save-updater/compare/v0.5.7...v0.5.8
[0.5.7]: https://github.com/djdarcy/ck3-save-updater/compare/v0.5.6...v0.5.7
[0.5.6]: https://github.com/djdarcy/ck3-save-updater/compare/v0.5.5...v0.5.6
[0.5.5]: https://github.com/djdarcy/ck3-save-updater/compare/v0.5.4...v0.5.5
[0.5.4]: https://github.com/djdarcy/ck3-save-updater/compare/v0.5.3...v0.5.4
[0.5.3]: https://github.com/djdarcy/ck3-save-updater/compare/v0.5.2...v0.5.3
[0.5.2]: https://github.com/djdarcy/ck3-save-updater/compare/v0.5.1...v0.5.2
[0.5.1]: https://github.com/djdarcy/ck3-save-updater/compare/v0.5.0...v0.5.1
[0.5.0]: https://github.com/djdarcy/ck3-save-updater/compare/v0.4.31...v0.5.0
[0.4.31]: https://github.com/djdarcy/ck3-save-updater/compare/v0.4.30...v0.4.31
[0.4.30]: https://github.com/djdarcy/ck3-save-updater/compare/v0.4.29...v0.4.30
[0.4.29]: https://github.com/djdarcy/ck3-save-updater/compare/v0.4.28...v0.4.29
[0.4.28]: https://github.com/djdarcy/ck3-save-updater/compare/v0.4.27...v0.4.28
[0.4.27]: https://github.com/djdarcy/ck3-save-updater/compare/v0.4.26...v0.4.27
[0.4.26]: https://github.com/djdarcy/ck3-save-updater/compare/v0.4.25...v0.4.26
[0.4.25]: https://github.com/djdarcy/ck3-save-updater/compare/v0.4.24...v0.4.25
[0.4.24]: https://github.com/djdarcy/ck3-save-updater/compare/v0.4.23...v0.4.24
[0.4.23]: https://github.com/djdarcy/ck3-save-updater/compare/v0.4.22...v0.4.23
[0.4.22]: https://github.com/djdarcy/ck3-save-updater/compare/v0.4.21...v0.4.22
[0.4.21]: https://github.com/djdarcy/ck3-save-updater/compare/v0.4.20...v0.4.21
[0.4.20]: https://github.com/djdarcy/ck3-save-updater/compare/v0.4.19...v0.4.20
[0.4.19]: https://github.com/djdarcy/ck3-save-updater/compare/v0.4.18...v0.4.19
[0.4.18]: https://github.com/djdarcy/ck3-save-updater/compare/v0.4.17...v0.4.18
[0.4.17]: https://github.com/djdarcy/ck3-save-updater/compare/v0.4.16...v0.4.17
[0.4.16]: https://github.com/djdarcy/ck3-save-updater/compare/v0.4.15...v0.4.16
[0.4.15]: https://github.com/djdarcy/ck3-save-updater/compare/v0.4.14...v0.4.15
[0.4.14]: https://github.com/djdarcy/ck3-save-updater/compare/v0.4.13...v0.4.14
[0.4.13]: https://github.com/djdarcy/ck3-save-updater/compare/v0.4.12...v0.4.13
[0.4.12]: https://github.com/djdarcy/ck3-save-updater/compare/v0.4.11...v0.4.12
[0.4.11]: https://github.com/djdarcy/ck3-save-updater/compare/v0.4.10...v0.4.11
[0.4.10]: https://github.com/djdarcy/ck3-save-updater/compare/v0.4.9...v0.4.10
[0.4.9]: https://github.com/djdarcy/ck3-save-updater/compare/v0.4.8...v0.4.9
[0.4.8]: https://github.com/djdarcy/ck3-save-updater/compare/v0.4.7...v0.4.8
[0.4.7]: https://github.com/djdarcy/ck3-save-updater/compare/v0.4.6...v0.4.7
[0.4.6]: https://github.com/djdarcy/ck3-save-updater/compare/v0.4.5...v0.4.6
[0.4.5]: https://github.com/djdarcy/ck3-save-updater/compare/v0.4.4...v0.4.5
[0.4.4]: https://github.com/djdarcy/ck3-save-updater/compare/v0.4.3...v0.4.4
[0.4.3]: https://github.com/djdarcy/ck3-save-updater/compare/v0.4.2...v0.4.3
[0.4.2]: https://github.com/djdarcy/ck3-save-updater/compare/v0.4.1...v0.4.2
[0.4.1]: https://github.com/djdarcy/ck3-save-updater/compare/v0.4.0...v0.4.1
[0.4.0]: https://github.com/djdarcy/ck3-save-updater/compare/75fdf16...v0.4.0
[0.3.30]: https://github.com/djdarcy/ck3-save-updater/compare/25ceb04...75fdf16
[0.3.29]: https://github.com/djdarcy/ck3-save-updater/compare/e5c9277...25ceb04
[0.3.28]: https://github.com/djdarcy/ck3-save-updater/compare/cf52462...e5c9277
[0.3.27]: https://github.com/djdarcy/ck3-save-updater/compare/4efc190...cf52462
[0.3.26]: https://github.com/djdarcy/ck3-save-updater/compare/b28f08d...4efc190
[0.3.25]: https://github.com/djdarcy/ck3-save-updater/compare/44a18ad...b28f08d
[0.3.24]: https://github.com/djdarcy/ck3-save-updater/compare/0446480...44a18ad
[0.3.23]: https://github.com/djdarcy/ck3-save-updater/compare/08cec93...0446480
[0.3.22]: https://github.com/djdarcy/ck3-save-updater/compare/dfbac98...08cec93
[0.3.21]: https://github.com/djdarcy/ck3-save-updater/compare/7d06813...dfbac98
[0.3.20]: https://github.com/djdarcy/ck3-save-updater/compare/54c386b...7d06813
[0.3.19]: https://github.com/djdarcy/ck3-save-updater/compare/40a7c58...54c386b
[0.3.18]: https://github.com/djdarcy/ck3-save-updater/compare/47ecec5...40a7c58
[0.3.17]: https://github.com/djdarcy/ck3-save-updater/compare/4ea7054...47ecec5
[0.3.16]: https://github.com/djdarcy/ck3-save-updater/compare/83927d5...4ea7054
[0.3.15]: https://github.com/djdarcy/ck3-save-updater/compare/25ee63f...83927d5
[0.3.14]: https://github.com/djdarcy/ck3-save-updater/compare/4c1eb0b...25ee63f
[0.3.13]: https://github.com/djdarcy/ck3-save-updater/compare/f6cac95...4c1eb0b
[0.3.12]: https://github.com/djdarcy/ck3-save-updater/compare/2387e3c...f6cac95
[0.3.11]: https://github.com/djdarcy/ck3-save-updater/compare/50a5f66...2387e3c
[0.3.10]: https://github.com/djdarcy/ck3-save-updater/compare/49bc7eb...50a5f66
[0.3.9]: https://github.com/djdarcy/ck3-save-updater/compare/9677c85...49bc7eb
[0.3.8]: https://github.com/djdarcy/ck3-save-updater/compare/d8a6cc5...9677c85
[0.3.7]: https://github.com/djdarcy/ck3-save-updater/compare/759db7e...d8a6cc5
[0.3.6]: https://github.com/djdarcy/ck3-save-updater/compare/da1ba8f...759db7e
[0.3.5]: https://github.com/djdarcy/ck3-save-updater/compare/c8e0a4e...da1ba8f
[0.3.4]: https://github.com/djdarcy/ck3-save-updater/compare/4d34899...c8e0a4e
[0.3.3]: https://github.com/djdarcy/ck3-save-updater/compare/9a64aff...4d34899
[0.3.2]: https://github.com/djdarcy/ck3-save-updater/compare/v0.3.1...9a64aff
[0.3.1]: https://github.com/djdarcy/ck3-save-updater/compare/v0.3.0...v0.3.1
[0.3.0]: https://github.com/djdarcy/ck3-save-updater/compare/v0.2.1...v0.3.0
[0.2.1]: https://github.com/djdarcy/ck3-save-updater/compare/v0.2.0...v0.2.1
[0.2.0]: https://github.com/djdarcy/ck3-save-updater/compare/v0.1.0...v0.2.0
[0.1.0]: https://github.com/djdarcy/ck3-save-updater/releases/tag/v0.1.0
