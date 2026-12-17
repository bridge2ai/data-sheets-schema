"""New records spell a resource root under the home directory as `~/…` (issue 7011).

`repo.resource_root` (#1550) put the launch checkout's absolute path, home
directory and account name included, into every record. From issue 7011 the
recorder writes the home-directory part as `~`, compared after resolving
both the home directory and the root; a root outside the home directory, or a
home directory that cannot be used, keeps the absolute path. Records made
before keep theirs, and every reader that turns the value back into a path
reads both forms. All paths here are invented under `tmp_path`.
"""
from __future__ import annotations

import hashlib
import subprocess
from copy import deepcopy
from pathlib import Path
from types import SimpleNamespace

import pytest
import yaml

from data_sheets_schema import provenance, resources

_ACCOUNT_HOME = provenance._account_home


@pytest.fixture(autouse=True)
def _home_from_the_environment(monkeypatch):
    """These fixtures stand a home directory up with `HOME`. The account's
    password-database home, which comes first (issue 7056), is set by the
    tests that are about it."""
    monkeypatch.setattr(provenance, "_account_home", lambda: None)


def _git(at: Path, *args: str) -> None:
    subprocess.run(["git", "-c", "user.name=fixture", "-c", "user.email=fixture",
                    "-c", "commit.gpgsign=false", *args],
                   cwd=at, check=True, capture_output=True, env=resources.git_env())


def _home(tmp_path: Path, monkeypatch, name: str = "home") -> Path:
    home = tmp_path / name
    home.mkdir(parents=True, exist_ok=True)
    monkeypatch.setenv("HOME", str(home))
    # No enclosing repository is consulted above the fixture tree.
    monkeypatch.setenv("GIT_CEILING_DIRECTORIES", str(tmp_path))
    return home


def _root(monkeypatch, at: Path, kind: str = "checkout") -> None:
    monkeypatch.setattr(resources, "resource_root", lambda: (at, kind))


def _checkout(at: Path) -> Path:
    at.mkdir(parents=True)
    _git(at, "init", "-q")
    _git(at, "commit", "-q", "--allow-empty", "-m", "fixture")
    return at


def _no_home_path(facts: dict, home: Path) -> None:
    text = provenance.dump_yaml(facts)
    assert str(home) not in text and str(home.resolve()) not in text


# --- the writer ---------------------------------------------------------------

def test_a_checkout_under_the_home_directory_is_recorded_home_relative(tmp_path, monkeypatch):
    home = _home(tmp_path, monkeypatch)
    root = _checkout(home / "projects" / "checkout")
    _root(monkeypatch, root)
    facts = provenance.repo_facts()
    assert facts["resource_root"] == "~/projects/checkout"
    assert facts["resource_kind"] == "checkout" and facts["commit"] and facts["dirty"] is False
    _no_home_path(facts, home)


def test_the_home_directory_itself_is_recorded_as_a_tilde(tmp_path, monkeypatch):
    home = _home(tmp_path, monkeypatch)
    _root(monkeypatch, home)
    facts = provenance.repo_facts()
    assert facts["resource_root"] == "~"
    assert facts["commit"] is None and facts["dirty"] is None
    assert "git could not answer for ~ " in facts["note"]
    _no_home_path(facts, home)


def test_a_root_outside_the_home_directory_keeps_its_absolute_path(tmp_path, monkeypatch):
    _home(tmp_path, monkeypatch)
    root = _checkout(tmp_path / "elsewhere" / "checkout")
    _root(monkeypatch, root)
    assert provenance.repo_facts()["resource_root"] == str(root)
    # A sibling whose name merely starts with the home directory's is outside it.
    sibling = tmp_path / "home-sibling" / "checkout"
    sibling.mkdir(parents=True)
    assert provenance.home_relative(sibling) == str(sibling)


@pytest.mark.parametrize("home", ["/", "", "relative/home"])
def test_an_unusable_home_directory_keeps_the_absolute_path(tmp_path, monkeypatch, home):
    monkeypatch.setenv("GIT_CEILING_DIRECTORIES", str(tmp_path))
    root = tmp_path / "relative" / "home"
    root.mkdir(parents=True)
    monkeypatch.chdir(tmp_path)          # a relative or empty HOME would resolve to here
    monkeypatch.setenv("HOME", home)
    _root(monkeypatch, root)
    assert provenance.repo_facts()["resource_root"] == str(root)
    assert provenance.home_relative(root) == str(root)
    assert provenance.expand_home_relative("~/projects/checkout") is None



def test_an_undeterminable_home_directory_keeps_the_absolute_path(tmp_path, monkeypatch):
    def no_home():
        raise RuntimeError("Could not determine home directory.")
    monkeypatch.setattr(Path, "home", staticmethod(no_home))
    root = tmp_path / "checkout"
    root.mkdir()
    assert provenance.home_relative(root) == str(root)
    assert provenance.expand_home_relative("~/checkout") is None


def test_home_and_root_are_compared_after_resolving_both(tmp_path, monkeypatch):
    real = tmp_path / "real-home"
    (real / "projects" / "checkout").mkdir(parents=True)
    link = tmp_path / "home-link"
    link.symlink_to(real, target_is_directory=True)
    monkeypatch.setenv("HOME", str(link))
    # The root spelled through the real directory, the home through a link.
    assert provenance.home_relative(real / "projects" / "checkout") == "~/projects/checkout"
    # The root spelled through a link that leads into the home directory.
    alias = tmp_path / "alias"
    alias.symlink_to(real / "projects", target_is_directory=True)
    assert provenance.home_relative(alias / "checkout") == "~/projects/checkout"


def test_an_installed_package_under_the_home_directory_is_recorded_home_relative(tmp_path, monkeypatch):
    home = _home(tmp_path, monkeypatch)
    site = home / "venvs" / "d4d" / "site-packages"
    site.mkdir(parents=True)
    monkeypatch.setattr(provenance, "_installed_files_changed", lambda: ([], True, [], False))
    _root(monkeypatch, site, "install")
    facts = provenance.repo_facts()
    assert (facts["resource_root"], facts["resource_kind"]) == ("~/venvs/d4d/site-packages", "install")
    _no_home_path(facts, home)
    outside = tmp_path / "opt" / "site-packages"
    outside.mkdir(parents=True)
    _root(monkeypatch, outside, "install")
    assert provenance.repo_facts()["resource_root"] == str(outside)


def test_the_notes_beside_the_root_spell_it_the_same_way(tmp_path, monkeypatch):
    home = _home(tmp_path, monkeypatch)
    # git answers for an enclosing repository, not the root.
    outer = _checkout(home / "outer")
    export = outer / "export"
    export.mkdir()
    _root(monkeypatch, export)
    facts = provenance.repo_facts()
    assert facts["resource_root"] == "~/outer/export"
    assert "git answers for ~/outer, not the resource root" in facts["note"]
    assert "git could not answer for ~/outer/export " in facts["note"]
    _no_home_path(facts, home)
    # git status fails at the root.
    root = _checkout(home / "projects" / "checkout")
    _root(monkeypatch, root)
    real = provenance._run_result
    monkeypatch.setattr(provenance, "_run_result",
                        lambda cmd, **kw: (False, "") if cmd[:2] == ["git", "status"] else real(cmd, **kw))
    facts = provenance.repo_facts()
    assert facts["resource_root"] == "~/projects/checkout" and facts["dirty"] is None
    assert facts["note"].startswith("git status failed at ~/projects/checkout:")
    _no_home_path(facts, home)


# --- the readers --------------------------------------------------------------

def test_a_home_relative_root_reads_back_to_the_root_it_was_written_from(tmp_path, monkeypatch):
    home = _home(tmp_path, monkeypatch)
    root = home / "projects" / "checkout"
    root.mkdir(parents=True)
    assert provenance.expand_home_relative(provenance.home_relative(root)) == root.resolve()
    assert provenance.expand_home_relative("~") == home.resolve()
    assert provenance.expand_home_relative("~/") == home.resolve()
    outside = tmp_path / "elsewhere"
    outside.mkdir()
    assert provenance.expand_home_relative(provenance.home_relative(outside)) == outside


@pytest.mark.parametrize("value", [None, "", "  ", 7, "relative/checkout", "~other/checkout",
                                   "~//", "~//etc", "~/../..", "~/projects/../../x"])
def test_a_value_that_names_no_root_reads_as_none(tmp_path, monkeypatch, value):
    # `~//…` and a `..` step are malformed, not a root (issue 7062).
    _home(tmp_path, monkeypatch)
    assert provenance.expand_home_relative(value) is None


def test_the_record_reader_expands_a_home_relative_root_and_keeps_an_absolute_one(tmp_path, monkeypatch):
    home = _home(tmp_path, monkeypatch)
    record = tmp_path / "X_provenance.yaml"
    record.write_text(yaml.safe_dump({"repo": {"resource_root": "~/projects/checkout"}}), encoding="utf-8")
    assert provenance._record_resource_root(record) == home.resolve() / "projects" / "checkout"
    before = tmp_path / "elsewhere" / "checkout"
    record.write_text(yaml.safe_dump({"repo": {"resource_root": str(before)}}), encoding="utf-8")
    assert provenance._record_resource_root(record) == before


def _remap_fixture(tmp_path: Path, repo: dict) -> tuple[Path, Path, Path]:
    """An owner checkout holding a preprocessed input, and a record under it
    whose `repo` block is `repo`."""
    tail = Path("data/preprocessed/concatenated/X_preprocessed.txt")
    owner = tmp_path / "owner"
    (owner / tail).parent.mkdir(parents=True)
    (owner / tail).write_text("owner bytes\n", encoding="utf-8")
    record = owner / "data/d4d_concatenated/fixture_core/run1/X_provenance.yaml"
    record.parent.mkdir(parents=True)
    record.write_text(yaml.safe_dump({"repo": repo}), encoding="utf-8")
    return tail, owner, record


def _entry(path: Path, owner_copy: Path) -> dict:
    return {"path": str(path), "sha256": hashlib.sha256(owner_copy.read_bytes()).hexdigest()}


def test_a_home_relative_root_still_restricts_the_preprocessed_remap(tmp_path, monkeypatch):
    """The R4 F4 restriction (test_replicate_structure) for a record written from issue 7011 on."""
    home = _home(tmp_path, monkeypatch)
    tail, owner, record = _remap_fixture(tmp_path, {"resource_root": "~/projects/worktree"})
    under_root = home.resolve() / "projects" / "worktree" / tail          # missing: remapped
    assert provenance.resolve_record_input(under_root, record) == owner / tail
    assert provenance.verify_entry(_entry(under_root, owner / tail), record=record) is True
    unrelated = tmp_path / "unrelated" / tail                             # missing: not remapped
    assert provenance.resolve_record_input(unrelated, record) == unrelated
    assert provenance.verify_entry(_entry(unrelated, owner / tail), record=record) is None


@pytest.mark.parametrize("home", ["/", "", "relative/home", None])
def test_a_home_relative_root_restricts_the_remap_where_no_home_is_usable(tmp_path, monkeypatch, home):
    """Issue 7055: a declared `~` root this process cannot expand restricts the
    remap. Read as "no root declared" it would allow every path, which the
    same record written with the absolute root does not."""
    monkeypatch.chdir(tmp_path)          # a relative or empty HOME would resolve to here
    if home is None:
        def no_home():
            raise RuntimeError("Could not determine home directory.")
        monkeypatch.setattr(Path, "home", staticmethod(no_home))
    else:
        monkeypatch.setenv("HOME", home)
    tail, owner, record = _remap_fixture(tmp_path, {"resource_root": "~/projects/worktree"})
    unrelated = tmp_path / "unrelated" / tail
    assert provenance.resolve_record_input(unrelated, record) == unrelated
    assert provenance.verify_entry(_entry(unrelated, owner / tail), record=record) is None


@pytest.mark.parametrize("value", ["~//", "~//etc", "~/../..", "~/projects/../../x", "relative/checkout"])
def test_a_declared_root_that_names_no_directory_restricts_the_remap(tmp_path, monkeypatch, value):
    _home(tmp_path, monkeypatch)
    tail, owner, record = _remap_fixture(tmp_path, {"resource_root": value})
    unrelated = tmp_path / "unrelated" / tail
    assert provenance.resolve_record_input(unrelated, record) == unrelated
    assert provenance.verify_entry(_entry(unrelated, owner / tail), record=record) is None


def test_a_record_that_declares_no_root_still_allows_the_remap(tmp_path, monkeypatch):
    """Records made before #1550 carry no `resource_root`; they keep the remap."""
    _home(tmp_path, monkeypatch)
    tail, owner, record = _remap_fixture(tmp_path, {})
    unrelated = tmp_path / "unrelated" / tail
    assert provenance.resolve_record_input(unrelated, record) == owner / tail


def test_a_root_under_a_linked_home_reads_back_physically(tmp_path, monkeypatch):
    """The reader expands `~` against the resolved home directory (issue 7059).
    The recorder wrote the physical root, so an input frozen under it is
    spelled physically too; expanding against the link's spelling would
    refuse it."""
    real = tmp_path / "real-home"
    real.mkdir()
    link = tmp_path / "home-link"
    link.symlink_to(real, target_is_directory=True)
    monkeypatch.setenv("HOME", str(link))
    tail, owner, record = _remap_fixture(tmp_path, {"resource_root": "~/projects/worktree"})
    under_root = real.resolve() / "projects" / "worktree" / tail
    assert provenance.resolve_record_input(under_root, record) == owner / tail


def test_a_home_relative_root_read_under_another_home_never_widens_the_remap(tmp_path, monkeypatch):
    """Read where `~` names another directory, a `~` root admits only paths
    under that directory's expansion. An input the writer froze under its
    own home is refused there (issue 7057 tracks that), never remapped."""
    _home(tmp_path, monkeypatch, "reader-home")
    tail, owner, record = _remap_fixture(tmp_path, {"resource_root": "~/projects/worktree"})
    writer_spelling = tmp_path / "writer-home" / "projects" / "worktree" / tail
    assert provenance.resolve_record_input(writer_spelling, record) == writer_spelling
    unrelated = tmp_path / "unrelated" / tail
    assert provenance.resolve_record_input(unrelated, record) == unrelated


# --- the account's home before HOME (issue 7056) --------------------------------

def test_the_accounts_home_comes_from_the_password_database(tmp_path, monkeypatch):
    pwd = pytest.importorskip("pwd")
    monkeypatch.setattr(pwd, "getpwuid", lambda uid: SimpleNamespace(pw_dir=str(tmp_path)))
    assert _ACCOUNT_HOME() == tmp_path

    def no_entry(uid):
        raise KeyError(uid)
    monkeypatch.setattr(pwd, "getpwuid", no_entry)
    assert _ACCOUNT_HOME() is None


def test_the_accounts_home_is_used_when_home_names_another_directory(tmp_path, monkeypatch):
    """A recorder whose HOME is an isolated directory still spells the
    account's home as `~`, and a reader expands it against the same one."""
    account = tmp_path / "account"
    account.mkdir()
    monkeypatch.setattr(provenance, "_account_home", lambda: account)
    isolated = _home(tmp_path, monkeypatch, "isolated")
    root = _checkout(account / "projects" / "checkout")
    _root(monkeypatch, root)
    facts = provenance.repo_facts()
    assert facts["resource_root"] == "~/projects/checkout"
    _no_home_path(facts, account)
    assert provenance.expand_home_relative("~/projects/checkout") == root.resolve()
    # A root under the isolated HOME alone is outside the account's home.
    elsewhere = isolated / "checkout"
    elsewhere.mkdir()
    assert provenance.home_relative(elsewhere) == str(elsewhere)


@pytest.mark.parametrize("account", [None, "/", "relative"])
def test_home_is_used_where_the_account_has_no_usable_home(tmp_path, monkeypatch, account):
    monkeypatch.setattr(provenance, "_account_home", lambda: None if account is None else Path(account))
    home = _home(tmp_path, monkeypatch)
    assert provenance.home_relative(home / "projects") == "~/projects"
    assert provenance.expand_home_relative("~/projects") == home.resolve() / "projects"


# --- spellings ------------------------------------------------------------------

def test_a_path_spelled_inside_the_home_but_resolving_outside_is_returned_resolved(tmp_path, monkeypatch):
    """Issue 7060: the home path must not leak through the spelling."""
    home = _home(tmp_path, monkeypatch)
    external = tmp_path / "external"
    (external / "data").mkdir(parents=True)
    (home / "ext").symlink_to(external, target_is_directory=True)
    assert provenance.home_relative(home / "ext" / "data") == str((external / "data").resolve())


@pytest.mark.parametrize("value", ["checkout", "projects/checkout", "C:\\data\\x"])
def test_a_relative_path_is_returned_as_given(tmp_path, monkeypatch, value):
    """Issue 7061: never resolved against the working directory."""
    home = _home(tmp_path, monkeypatch)
    monkeypatch.chdir(home)
    assert provenance.home_relative(value) == value


# --- the record contract ------------------------------------------------------

def test_a_record_with_a_home_relative_root_validates(tmp_path, monkeypatch):
    home = _home(tmp_path, monkeypatch)
    root = _checkout(home / "projects" / "checkout")
    _root(monkeypatch, root)
    bundle = tmp_path / "source.txt"
    bundle.write_text("Fictional input for metadata schema validation only.\n", encoding="utf-8")
    record = provenance.build_record("EXAMPLE", "claudecode_api", "synthetic-schema_rep1", mode="live",
                                     input_bundle=bundle, input_verified=True, concat_dir=tmp_path,
                                     manifest=None, selected_manifest=None, outputs={}).data
    assert record["repo"]["resource_root"] == "~/projects/checkout"
    # The record schema declares `repo` as an open block: the structural
    # contract reports nothing for the `~` spelling.
    report = provenance._record_validator(provenance.record_schema_path()).validate(record, "GenerationRecord")
    assert [str(r.message) for r in report.results] == []
    # And the full check reads the same as for the absolute spelling (its
    # profile check cannot resolve the fixture checkout's commit either way).
    absolute = deepcopy(record)
    absolute["repo"]["resource_root"] = str(root)
    verdict = provenance.check_record(record)
    assert verdict[1] is None and verdict == provenance.check_record(absolute)
