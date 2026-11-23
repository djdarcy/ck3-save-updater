# ck3-save-updater documentation

ck3-save-updater does two things. It brings an old Crusader Kings III save up to the game version you have installed. It also edits a save: it changes one thing you ask for, such as a character's sex or an event waiting to happen. These pages explain how to use it and what it does. New here? Start with the [Quick start](https://github.com/djdarcy/ck3-save-updater#quick-start) in the main README.

## Updating a save

- [Updating a save](updating-a-save.md): the whole process, from `status` to `update`, and how to do it by hand.
- [The reference save](reference-save.md): how to make a new game on your campaign's date, with `reference-mod`.
- [Old game files](old-game-files.md): what the tool brings forward from older versions, and how to fetch an older build's files when you need them.
- [Glossary](glossary.md): every term the tool uses, and every header `status` prints.

## What the updater adds beyond the game

- [For a 1.8 save](what-the-tool-adds-1.8-to-1.20.md): what the game alone keeps, gets wrong and loses on the way from 1.8 to 1.20, and what the updater does instead.
- [After 1.21's own conversion](what-the-tool-adds-1.20-to-1.21.md): what the game's conversion of a 1.20 save keeps, gets wrong and loses, and what the updater repairs.
- [What changed in 1.21, and why](what-changed-in-1.21-and-why.md): the new economy, with what Paradox said beside what the files show, and what to open first in a carried campaign.

## Editing a save

- [Editing a save](editing-a-save.md): change one thing on purpose and undo it. A character's sex, the events queued for a character, a copy of an artifact.
- [Writing an edit](writing-a-patch.md#writing-an-edit): your own edits, in your packs folder, with no code for the simple ones.

## Settings and options

- [Options](options.md): the options you will use most.
- [Configuration](config.md): the settings file and the environment variables.
- [Output and verbosity](output-and-verbosity.md): `-v`, `-q` and `--show`.

## When something looks wrong

- [Troubleshooting](troubleshooting.md): what the common messages mean, and what to do about them.
- [Checking a save](lint.md): what `lint` checks before you load an updated save.
- [Reports](reports.md): what the report beside each updated save contains.
- [Differences from the game](differences-from-the-game.md): where the tool deliberately does something other than the game's own conversion.
- [What doesn't carry over](not-carried-over.md): what an old save has that the current game no longer keeps, and where to ask for it back.

## How it works

- [Rules](rules.md): every built-in rule, what it changes, and why.
- [Where a value comes from](policies.md): the decisions that take a value from your campaign or from the new game, and the questions you can answer either way.
- [New-map regions](new-map-regions.md): how the regions the 1.20 map added are brought into an older save.
- [Platform support](platform-support.md): what the tool is tested on.

## Your own fixes

- [Writing a patch](writing-a-patch.md): your own fixes, as `patch.toml` files in your packs folder.

## Advanced tools

- [gamediff](gamediff.md): what a game update changed, and which of those changes your save uses.
- [soak](soak.md): load a save in the game and watch it run. This one starts the game.
- [Tools](tools.md): `ck3update tools` lists and runs the project's standalone scripts.
- [Thinning a save's population](thin-population.md): a diagnostic copy of a save with fewer characters.

## Project

- [Download and install statistics](stats/): updated daily.
- [CHANGELOG](https://github.com/djdarcy/ck3-save-updater/blob/main/CHANGELOG.md): what each release changed.
- [The project on GitHub](https://github.com/djdarcy/ck3-save-updater): issues, discussions and the source.