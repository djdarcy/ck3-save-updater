# Tools

The `tools` command finds and runs two kinds of tool:

- **The toolbox.** Small read-only tools that ship with the package and answer one question about your saves. These are what `tools list` shows. [The toolbox](#the-toolbox) below says what each one answers.
- **The scripts.** The project also keeps a folder of standalone Python scripts, `tests/one-offs`: small checks and fixes written while working on a save. There are a couple of hundred of them, so `tools list` shows them only when you ask, with `--dev` or the environment variable `CK3UPDATE_TOOLS_ALL=1`.

`tools run` runs a tool of either kind by name, and `tools path` prints where one is. Nothing extra needs installing.

The command never changes a tool, and writes nothing anywhere. Each tool runs exactly as it would if you ran it yourself: as its own process, from your current folder, with your terminal's input and output and the arguments you give. `tools run` exits with the tool's own exit code. A toolbox tool runs as `python -m ck3_save_migrator.toolbox.<name>`. A script runs as a file, `python <script>`, never as a module, whatever else its folder holds.

## Using it

```bash
ck3update tools list
ck3update tools list --dev
ck3update tools run record --county c_vianden "Old.ck3" "New.ck3"
ck3update tools run diff_saves "Old.ck3" "New.ck3"
ck3update tools path diff_saves
```

- `tools list` prints one line per toolbox tool: its name and what it does. When a scripts folder is found, one more line (on stderr) says how many scripts were not listed.
- `tools list --dev` lists the toolbox and then every script, under their own headings. Setting `CK3UPDATE_TOOLS_ALL=1` does the same for every `tools list`. A script's description is the first line of its docstring (empty when it has none). Nothing is run or imported to list it; the docstring is read from the file.
- `tools run <name> [args...]` runs the tool `<name>` with every argument after the name passed on unchanged, options included. You do not need `--dev` to run a script. When the toolbox and the scripts folder both have a tool by that name, the toolbox's runs, and `tools list --dev` marks the script.
- `tools run <name> --help` shows the tool's own help when the tool has one. A script that parses its arguments (it uses `argparse` or a similar library) gets `--help` like any other argument and answers it itself.
- Many of the older scripts read their arguments by hand and do not know `--help`. Passing it on could make such a script do its work with `--help` as an input. For those, `tools run <name> --help` (or `-h`) prints the script's docstring and where the script is, and runs nothing.
- `tools path <name>` prints the script's full path, for opening it or running it yourself.

Every `*.py` file directly in the scripts folder is a script tool, named by its file name without `.py`. Other files and subfolders are not tools. Every module in the package's toolbox that defines `main` is a toolbox tool; its helper modules are not. An unknown name is refused, naming it, with exit code 2.

## The toolbox

Each tool takes its saves oldest first. A save is a path, `label=path` to name its column, or `@name` from a saves file (`--saves FILE`, a TOML table `[saves]` of `name = "path"`). None of them writes to a save.

To change a save, use `ck3update edit` instead ([Editing a save](editing-a-save.md)). For example, `ck3update edit My_Campaign.ck3 repair-artifacts realm --dry-run` counts the worn artifacts in your realm and writes nothing.

| Tool | The question it answers |
|---|---|
| `record` | What does one record hold in each save, and which fields changed? `--char ID`, `--title KEY`, `--county KEY`, or `--path DATABASE --id KEY`. |
| `record --kind` | How does a whole database differ between saves? `--kind culture_manager/cultures --join culture_template,name` joins the entries by a field, because an update renumbers them. |
| `holders` | Who holds what in each save? `--who` a person, `--title` titles, `--top N` the largest holders, `--rank-changes` who moved to another tier. |
| `holders --realm` | Who left your realm between the first save and the last, and who joined it? |
| `holders --dejure` | Which counties sit under a different de jure duchy? Give another tier letter for other titles. |
| `holders --created`, `--removed` | Which titles does one save have that the other lacks, and who holds them? |
| `holders --capitals` | Which held counties have no capital barony, two, or a capital someone other than the count holds? A save the game wrote has none. |
| `census` | Which historical characters does a reference save have that your campaign lacks? |
| `relations` | Which links between people and titles did an update keep, change or lose? |
| `databases` | How many entries does each database hold in each save? `--fields DATABASE` shows how often each field is written. |
| `logs` | What does the game's error log say? One log shows its largest families of messages. Two logs show what is new, gone or changed. `--listing TAG` reads what a listing script logged. |

```bash
ck3update tools run holders before=Old.ck3 after=New.ck3 --realm
ck3update tools run databases fresh=New_Game.ck3 mine=My_Save.ck3 --only-diff 2
ck3update tools run logs before/error.log after/error.log --grep "Unexpected token"
```

`holders` remembers what it read from each save, so a second question about the same saves is quick. `holders --forget` clears that.

## Writing a script of your own

Look first in `tests/one-offs/INDEX.md`. It lists every script in the folder by the question it asks, and it names the tool when one already answers that question.

When nothing does, copy `tests/one-offs/_template.py`. It opens saves the way the toolbox does, and its docstring asks for four things before the first run: the question, what you expect, a case whose answer you already know, and the result.

To add the new script to the index, add a line for it to `tests/one-offs/INDEX-questions.tsv` and run `python scripts/one_offs_index.py`.

## Checking that tests notice a change

A test written after its code has never been seen to fail. `tests/harness/redgreen.py` shows whether it can: it makes one small change to the code at a time, runs the tests, and reports RED when they noticed and GREEN when they did not.

Every change is made in a temporary copy of the repository, never in your own files. A run that is stopped part-way leaves your files as they were.

The changes are listed in a TOML file:

```toml
select = ["tests/test_roads.py"]

[[mutant]]
name = "route links kept"
file = "ck3_save_migrator/roads.py"
old = '        body, n = _ROUTES.subn(b"", body)'
new = '        n = 0'
```

```bash
python tests/harness/redgreen.py tests/harness/mutants/roads.toml
```

The text in `old` must appear exactly once in the file. The run stops before changing anything when it does not, or when the tests fail on the unchanged copy. `tests/harness/mutants/` holds the lists already written.

## Scripts that act on the game

Some scripts start the game, send input to its window, pause a running game's threads to read them, or write files in the game's folder under Documents. `tools list` marks each of them with `[acts on the game: run needs --acts-on-game]`, and `tools run` refuses one unless you ask for it:

```bash
ck3update tools run --acts-on-game launch_load_test my-run -debug_mode
```

The flag goes after `run` and before the script's name. Without it the command says why it stopped and exits with code 2. Nothing is started. Without the flag, `--help` on such a script prints its docstring and never starts it, whether or not it has a help of its own.

A script is marked by one comment line in its own source, so the mark stays with the script wherever it is copied:

```python
# ck3update-tools: acts-on-game
```

Add that line to a script of your own that acts on the game. A script without the line runs as before.

## Where the scripts are found

The first of these that is set:

1. `--scripts-dir <folder>`, written after `tools` and before `list`, `run` or `path`: `ck3update tools --scripts-dir my_scripts list`;
2. the environment variable `CK3SM_SCRIPTS_DIR`;
3. the `tests/one-offs` folder of the source checkout the tool is running from. An installed package has no such folder.

The toolbox needs no scripts folder, so `tools list`, and `tools run` of a toolbox tool, work in an installed package. When no scripts folder is found, `tools list --dev` and a script name given to `tools run` or `tools path` say so and exit with code 2.

## A tool in a run patch

A [run patch](writing-a-patch.md#when-to-run-a-program-instead-run) can name a script from the scripts folder instead of spelling out its command:

```toml
[run]
tool = "edit_save"
args = ["@@input@@", "@@output@@"]
```

This runs `<scripts folder>/edit_save.py` with the Python running the tool, followed by `args`, which take the same `@@name@@` variables as `command`: the same command `tools run` builds. It is the same as `command = ["@@python@@", "<scripts folder>/edit_save.py", "@@input@@", "@@output@@"]`. The scripts folder is the variable `scripts_dir` when given (`--var scripts_dir=<folder>`), else found as above; when there is none, or the script is not in it, the patch is refused, naming the folder. Like any run patch in a pack folder, it needs `--allow-run`, or a trusted pack in your packs folder.

A script marked as acting on the game (the `# ck3update-tools: acts-on-game` line above) gets the same gate here as in `tools run`. The patch must say so in its `[run]` table:

```toml
[run]
tool = "launch_load_test"
args = ["@@input@@"]
acts_on_game = true
```

Without `acts_on_game = true`, a patch naming such a script is refused before anything is written or started, naming the script. A patch naming an unmarked script needs no such line. `acts_on_game` goes with `tool` only.
