# _vendor

This folder holds code copied in from the author's other projects, so the package runs without installing them.

The underscore marks it as not part of the public interface. Each piece records where it came from, and whether it has changed since.

- `colors.py` is the color helper from dazzlecmd-lib. Its header gives the commit it was copied at. It matches upstream apart from two changes it lists: a `BLUE` constant, and the `CK3UPDATE_COLOR` environment variable.
- `linkkinds.py` names what kind of link or reparse point a path is (a symlink, a junction, a WSL link, an app alias, a cloud placeholder, a deduplicated file), from one `os.lstat`, never opening or following it. It is `dazzlecmd_lib/core/safedel/_linkkinds.py`, copied byte for byte (`cp`) from dazzlecmd-lib 0.10.54-alpha, where it was added in 0.10.53-alpha (commit 7232403). Its sha256 is `f841a3ee5172d159a89d06da16db3822592a7155f4fcdee21bc549a1890849ed`, the same at the tag and here. The safedel session supplied it on djdarcy's wish for one authoritative link check (2026-11-27). Its tests are `tests/test_vendor_linkkinds.py`, from dazzlecmd-lib's `tests/test_core_safedel_linkkinds.py` (sha256 `5a600f55...`) with two edits: the import line names this folder, and `test_copy_first_never_reads_an_item_it_must_not` is removed (it tests safedel's store, not the catalogue). 16 tests, on Python 3.11 and 3.12. If the module moves to dazzle-filekit, its names stay the same; switch the import and compare the hash.
- `savediff/` compares saves by entity rather than by line (`text`, `shape`, `keys`, `ids`, `schema`, `graph`). It lives here until it becomes its own repository. It must not import the host package, and a test enforces that. `savediff/_VENDORED.md` names every file and where each part came from.

## Who reads it

`cli.py` and `plan.py` import `colors`. `baselines.py`, `lint.py` and `scripts/conversion_scorecard.py` use `savediff.keys` and `savediff.text`. Tests use more of `savediff`.

## How it ships

It is ordinary package code.

## Oddities

`savediff` was lifted out of this package's own `gamestate.py` and `idschema.py`, so the same logic exists in two places. The copy is deliberate, to keep `savediff` free of host imports. Both copies have to be kept in step until one of them goes.
