"""Tests for the version module."""

from ck3_save_migrator._version import (
    MAJOR, MINOR, PATCH, PHASE, PROJECT_PHASE,
    get_version, get_base_version, get_display_version, get_pip_version,
    __app_name__,
)


def test_app_name():
    assert __app_name__ == "ck3-save-updater"


def test_version_components():
    assert isinstance(MAJOR, int)
    assert isinstance(MINOR, int)
    assert isinstance(PATCH, int)


def test_phase_valid():
    """PHASE is empty (a stable release) or a string like 'alpha', 'beta', 'rc1'."""
    assert isinstance(PHASE, str)


def test_get_version_returns_string():
    v = get_version()
    assert isinstance(v, str)
    assert len(v) > 0


def _version_file_uncommitted() -> bool:
    """True when _version.py differs from HEAD in a git checkout: a bump waiting for its commit."""
    import subprocess
    from pathlib import Path
    from ck3_save_migrator import _version
    f = Path(_version.__file__)
    try:
        r = subprocess.run(["git", "-C", str(f.parent), "diff", "--quiet", "HEAD", "--", f.name],
                           capture_output=True, timeout=10)
    except (OSError, subprocess.SubprocessError):
        return False
    return r.returncode == 1                      # 1: differs; 0: as committed; anything else: not a checkout


def base_version_agrees(base: str, parts: tuple[int, int, int], uncommitted) -> bool:
    """Whether the hook-stamped version string ``base`` agrees with the components ``parts``.

    The pre-commit hook stamps the string (scripts/repokit-common/hooks/pre-commit, update-version.sh --auto), so a
    committed tree must agree exactly. Between a bump and its commit the string lags, which is the expected state, not
    a fault (djdarcy, 2026-11-29: "Sure for the noisy version."; the tools worker's proposal of 01:24). ``uncommitted``
    is asked only when the two differ."""
    if base.startswith("{}.{}.{}".format(*parts)):
        return True
    stamped = tuple(int(x) for x in base.split("-")[0].split(".")[:3])
    return bool(uncommitted()) and parts > stamped


def test_base_version_format():
    """The stamped string agrees with MAJOR.MINOR.PATCH, or is behind them in an uncommitted bump."""
    base = get_base_version()
    assert base_version_agrees(base, (MAJOR, MINOR, PATCH), _version_file_uncommitted), (
        f"the version string says {base}, the components {MAJOR}.{MINOR}.{PATCH}: a committed tree must agree "
        "(was a commit made without the hooks?)")


def test_the_version_check_is_strict_on_a_committed_tree_and_lets_a_pending_bump_through():
    import pytest
    committed, pending = (lambda: False), (lambda: True)
    assert base_version_agrees("0.6.172", (0, 6, 172), committed)
    assert not base_version_agrees("0.6.171", (0, 6, 172), committed)       # a commit made without the hooks
    assert base_version_agrees("0.6.171", (0, 6, 172), pending)             # a bump waiting for its commit
    assert base_version_agrees("0.6.172", (0, 7, 0), pending)               # a minor bump resets PATCH
    assert not base_version_agrees("0.6.173", (0, 6, 172), pending)         # a string ahead of its components
    with pytest.raises(ValueError):
        base_version_agrees("x.y", (0, 6, 172), pending)                    # a string that does not parse


def test_display_version_includes_project_phase():
    display = get_display_version()
    if PROJECT_PHASE and PROJECT_PHASE != "stable":
        assert PROJECT_PHASE.upper() in display
    else:
        assert display == get_base_version()


def test_pip_version_pep440():
    pip_v = get_pip_version()
    assert "-" not in pip_v
    if PHASE:
        assert any(c.isalpha() for c in pip_v.split(".")[-1])
    else:
        assert all(c.isdigit() or c == "." for c in pip_v)


def test_dash_capital_v_prints_the_version_as_dash_dash_version_does(capsys):
    """`ck3update -V` is the short form of `--version` (djdarcy, 2026-11-03)."""
    import pytest
    from ck3_save_migrator import cli
    outs = []
    for flag in ("-V", "--version"):
        with pytest.raises(SystemExit) as ex:
            cli.main([flag])
        assert ex.value.code == 0
        outs.append(capsys.readouterr().out)
    assert outs[0] == outs[1] == f"{__app_name__} {get_display_version()}\n"
