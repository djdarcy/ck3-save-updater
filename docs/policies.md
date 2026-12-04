# Where a value comes from: your campaign or the new game

When the tool fills in or changes something in your save, the value can come from two places: what your campaign already had, or what the new version's own game sets up for the same thing (read from a reference save). Most rules have one obvious source. The decisions below are the ones where either side could supply the value, so the tool takes one of them. They are listed here so you can see them together.

The questions the tool can ask you are read along the same line. `--auto all=mygame` prefers what your campaign had; `--auto all=newgame` prefers what the new game sets up; `--auto all` takes each question's default. A question can have an answer between the two, or a default that is neither, so each question says what the two preferences mean for it. `ck3update status` lists the questions an update will ask, and `--auto @file` reads your answers from a file ([Updating a save](updating-a-save.md)).

| Decision | Rule | What is decided | Takes | Exactly | You can choose |
|---|---|---|---|---|---|
| county-rite | R12 | a county with no rite (1.8.1 left two without one) | your campaign | the county holder's rite, else the player's | no |
| county-culture | R52 | a county with no culture (the same two counties) | the new game | the 1.21 reference's culture for that county | no |
| person-culture | R51 | a person whose culture cannot resolve (no culture, and a house with no head) | the new game | the same person's culture in the reference: the 1.20 one the transplant copied them from first, then the 1.21 one | no |
| title-type | R38 | a title type the game's conversion left empty | the new game | what decides that type in a fresh 1.21 game | no |
| province-size | R40 | a province's size | the larger | a fresh 1.21 game's size where it is larger; never lowered | no |
| resource-district | R46 | a province whose old resource building has a district, while the game placed another one in its slot | a question | minor: the old building as a small one inside the game's district | `--auto resources=keep\|minor\|replace` (mygame: replace, newgame: keep) |
| new-duchies | R50, R14 | counties still in an old duchy while a duchy the current game added has none | a question | fix: moved into the new duchy, as a fresh game has them; the duchy goes to the old duke when he held the old duchy and all its counties in your realm; a county a fresh game puts in another duchy your save has moves there too | `--auto duchies=fix\|leave` (both preferences leave them) |
| lost-land | R55 | land your realm held in your last 1.20 save that someone outside it holds after the repairs | a question | accommodating: you get a pressed claim on its county, written on both sides of the claim | `--auto lost_land=strict\|accommodating` (mygame: accommodating, newgame: strict) |
| lost-buildings | R41, R42 | a holding whose carried districts are more than its settlement size gives room for | a question | grow: the settlement's size is raised to the lowest level that holds them all, and never lowered. Strict keeps the size and each old building's first replacement only, and names the rest as lost | `--auto lost_buildings=strict\|grow` (mygame: grow, newgame: strict) |

## Where they disagree

The first two rows fill the same two counties, c_sobrarbe and c_huesca, from opposite sides: their rite from your campaign (their holder's), their culture from the new game. Which side both should take is an open decision. Until it is made, the tool keeps doing what it does today.
