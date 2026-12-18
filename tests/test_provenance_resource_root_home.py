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
    under that directory's expansion. An input an earlier record froze
    absolute under the writer's own home is refused there, never remapped;
    from issue 7057 a new record spells it `~/…` (tests below)."""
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


# --- input and prompt paths (issue 7057) -----------------------------------------
#
# From issue 7057 a new record spells `inputs.bundle_path`, `inputs.chunks.path`,
# `inputs.source_manifest.path` and `prompts.files[].path` under the account's
# home as `~/…`, as it spells `repo.resource_root`, and every reader that turns
# one into a file expands it through `provenance.recorded_input_path`.

def _inputs_under(at: Path) -> tuple[Path, Path, Path]:
    """A bundle, its sidecar chunk manifest and a source manifest under `at`."""
    from data_sheets_schema.chunking import write_manifest_for
    data = at / "data"
    data.mkdir(parents=True)
    bundle = data / "EXAMPLE_bundle.txt"
    bundle.write_text("Fictional input for a home-relative record.\n", encoding="utf-8")
    chunks, _ = write_manifest_for(bundle)
    manifest = data / "example_source_manifest.yaml"
    manifest.write_text("projects: {}\n", encoding="utf-8")
    return bundle, chunks, manifest


def _built(tmp_path: Path, bundle: Path, chunks: Path, manifest: Path, prompts=None) -> dict:
    return provenance.build_record("EXAMPLE", "claudecode_api", "synthetic_rep1", mode="live",
                                   input_bundle=bundle, input_verified=True, concat_dir=tmp_path,
                                   manifest=manifest, selected_manifest=None, chunk_manifest=chunks,
                                   prompt_paths=prompts, outputs={}).data


def _sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _md5(path: Path) -> str:
    return hashlib.md5(path.read_bytes()).hexdigest()


@pytest.mark.parametrize("where", ["home", "outside"])
def test_a_new_record_spells_its_input_paths_home_relative_under_the_home(tmp_path, monkeypatch, where):
    """D76 freezes registered inputs absolute (`freeze_inputs`); under the
    home directory the record now spells them `~/…` and elsewhere keeps the
    absolute path, as before."""
    home = _home(tmp_path, monkeypatch)
    at = home / "projects" / "worktree" if where == "home" else tmp_path / "elsewhere" / "worktree"
    bundle, chunks, manifest = _inputs_under(at)
    record = _built(tmp_path, bundle, chunks, manifest)
    inputs = record["inputs"]
    spelled = (inputs["bundle_path"], inputs["chunks"]["path"], inputs["source_manifest"]["path"])
    if where == "home":
        assert spelled == ("~/projects/worktree/data/EXAMPLE_bundle.txt",
                           "~/projects/worktree/data/EXAMPLE_bundle_chunks.yaml",
                           "~/projects/worktree/data/example_source_manifest.yaml")
        _no_home_path(inputs, home)
    else:
        assert spelled == (str(bundle), str(chunks), str(manifest))
    # The YAML the record is written as keeps the spelling (a bare `~` alone would read as null).
    assert yaml.safe_load(provenance.dump_yaml(record))["inputs"] == inputs
    # Each reads back to the file it was written from, which still hashes to the record.
    for spelling, file in zip(spelled, (bundle, chunks, manifest)):
        assert provenance.recorded_input_path(spelling) == file.resolve()
    assert inputs["bundle_md5"] == _md5(bundle) and inputs["source_manifest"]["md5"] == _md5(manifest)
    assert provenance.verify_entry(inputs["chunks"]) is True


@pytest.mark.parametrize("where", ["home", "outside"])
def test_a_prompt_outside_the_checkout_is_spelled_home_relative_under_the_home(tmp_path, monkeypatch, where):
    home = _home(tmp_path, monkeypatch)
    prompt = (home / "prompts" if where == "home" else tmp_path / "elsewhere") / "example_prompt.md"
    prompt.parent.mkdir(parents=True)
    prompt.write_text("Fictional prompt text.\n", encoding="utf-8")
    facts = provenance.prompt_facts([prompt])
    [entry] = facts["files"]
    assert entry["path"] == ("~/prompts/example_prompt.md" if where == "home" else str(prompt))
    assert entry["sha256"] == _sha(prompt) and entry["exists"] is True
    if where == "home":
        _no_home_path(facts, home)
    assert provenance.verify_entry(entry) is True


def test_a_record_spells_every_input_under_the_home_and_validates(tmp_path, monkeypatch):
    home = _home(tmp_path, monkeypatch)
    bundle, chunks, manifest = _inputs_under(home / "projects" / "worktree")
    prompt = home / "prompts" / "example_prompt.md"
    prompt.parent.mkdir(parents=True)
    prompt.write_text("Fictional prompt text.\n", encoding="utf-8")
    record = _built(tmp_path, bundle, chunks, manifest, prompts=[prompt])
    _no_home_path({"inputs": record["inputs"], "prompts": record["prompts"]}, home)
    report = provenance._record_validator(provenance.record_schema_path()).validate(record, "GenerationRecord")
    assert [str(r.message) for r in report.results] == []


# The issue 7057 probe: the root and the input were written under one account's
# home, the worktree is gone, and the owner's copy is present.

def _gone_worktree_input(tmp_path: Path) -> tuple[str, Path, Path]:
    tail, owner, record = _remap_fixture(tmp_path, {"resource_root": "~/proj/wt-gone"})
    return "~/proj/wt-gone/" + tail.as_posix(), owner / tail, record


@pytest.mark.parametrize("reader", ["writer-home", "reader-home"])
def test_a_home_relative_input_remaps_to_the_owner_copy_on_any_account(tmp_path, monkeypatch, reader):
    from data_sheets_schema.backfill_checks import declared_bundle
    _home(tmp_path, monkeypatch, reader)
    recorded, owner_copy, record = _gone_worktree_input(tmp_path)
    entry = {"path": recorded, "sha256": _sha(owner_copy)}
    assert provenance.verify_entry(entry, record=record) is True
    assert provenance.resolve_record_input(Path(recorded), record) == owner_copy
    assert declared_bundle({"inputs": {"bundle_path": recorded}}, record) == owner_copy
    # An input outside the declared root is not remapped, on any account.
    outside = "~/proj/other/" + owner_copy.relative_to(record.parents[4]).as_posix()
    assert provenance.resolve_record_input(Path(outside), record) == provenance.recorded_input_path(outside)
    assert provenance.verify_entry({"path": outside, "sha256": entry["sha256"]}, record=record) is None


def test_a_home_relative_input_reads_the_worktree_copy_where_it_exists(tmp_path, monkeypatch):
    home = _home(tmp_path, monkeypatch, "reader-home")
    recorded, owner_copy, record = _gone_worktree_input(tmp_path)
    here = home / "proj" / "wt-gone" / owner_copy.relative_to(record.parents[4])
    here.parent.mkdir(parents=True)
    here.write_bytes(owner_copy.read_bytes())
    assert provenance.resolve_record_input(Path(recorded), record) == here.resolve()
    assert provenance.verify_entry({"path": recorded, "sha256": _sha(here)}, record=record) is True


def _unusable_home(tmp_path: Path, monkeypatch, home) -> None:
    monkeypatch.chdir(tmp_path)          # a relative or empty HOME would resolve to here
    if home is None:
        def no_home():
            raise RuntimeError("Could not determine home directory.")
        monkeypatch.setattr(Path, "home", staticmethod(no_home))
    else:
        monkeypatch.setenv("HOME", home)


@pytest.mark.parametrize("home", ["/", "", "relative/home", None])
def test_a_home_relative_input_with_no_usable_home_is_unknown_and_never_remapped(tmp_path, monkeypatch, home):
    from data_sheets_schema.backfill_checks import declared_bundle
    _unusable_home(tmp_path, monkeypatch, home)
    recorded, owner_copy, record = _gone_worktree_input(tmp_path)
    assert provenance.recorded_input_path(recorded) is None
    assert provenance.resolve_record_input(Path(recorded), record) is None
    assert provenance.verify_entry({"path": recorded, "sha256": _sha(owner_copy)}, record=record) is None
    assert declared_bundle({"inputs": {"bundle_path": recorded}}, record) is None
    assert declared_bundle({"inputs": {"bundle_path": recorded}}) is None
    provenance.bundle_blob_history.cache_clear()
    with pytest.raises(provenance.GitUnavailable, match="cannot be expanded here"):
        provenance.bundle_bytes_for(recorded, sha256=_sha(owner_copy))
    with pytest.raises(provenance.GitUnavailable, match="cannot be expanded here"):
        provenance.bundle_blob_history(recorded)


@pytest.mark.parametrize("value", ["~//etc/x.txt", "~/../x.txt", "~/proj/../../x.txt", "~other/x.txt"])
def test_a_malformed_home_relative_input_names_no_file(tmp_path, monkeypatch, value):
    _home(tmp_path, monkeypatch)
    tail, owner, record = _remap_fixture(tmp_path, {"resource_root": "~/proj/wt-gone"})
    expected = None if value.startswith("~/") else Path(value)       # `~user` is a relative name, as before
    assert provenance.recorded_input_path(value) == expected
    assert provenance.verify_entry({"path": value, "sha256": _sha(owner / tail)}, record=record) is None


@pytest.mark.parametrize("value", ["/abs/data/x.txt", "data/x.txt", Path("/abs/data/x.txt")])
def test_an_earlier_record_reads_its_paths_exactly_as_before(tmp_path, monkeypatch, value):
    _home(tmp_path, monkeypatch)
    assert provenance.recorded_input_path(value) == Path(value)
    assert provenance.is_home_relative(value) is False


def test_the_spelling_comparison_matches_a_selected_path_by_its_home_relative_form(tmp_path, monkeypatch):
    home = _home(tmp_path, monkeypatch)
    selected = home / "proj" / "wt" / "x.txt"
    selected.parent.mkdir(parents=True)
    selected.write_text("x\n", encoding="utf-8")
    assert provenance.same_recorded_input("~/proj/wt/x.txt", str(selected))
    assert provenance.same_recorded_input(str(selected), str(selected))
    assert provenance.same_recorded_input(None, None)
    assert not provenance.same_recorded_input("~/proj/wt/y.txt", str(selected))
    assert not provenance.same_recorded_input("~/proj/wt/x.txt", None)
    assert not provenance.same_recorded_input("~/proj/wt/x.txt", "proj/wt/x.txt")
    monkeypatch.setenv("HOME", "/")
    assert not provenance.same_recorded_input("~/proj/wt/x.txt", str(selected))


# --- every reader that turns a recorded input or prompt path into a file ---------

def _home_inputs(tmp_path: Path, monkeypatch) -> tuple[Path, Path, Path, Path, dict]:
    """Inputs under a worktree in the home directory, and the record's inputs
    block spelling them `~/…` with their hashes."""
    home = _home(tmp_path, monkeypatch)
    root = home / "proj" / "wt"
    bundle, chunks, manifest = _inputs_under(root)
    inputs = {"bundle_path": "~/proj/wt/data/EXAMPLE_bundle.txt", "bundle_md5": _md5(bundle),
              "bundle_sha256": _sha(bundle),
              "chunks": {"path": "~/proj/wt/data/EXAMPLE_bundle_chunks.yaml", "sha256": _sha(chunks),
                         "md5": _md5(chunks)},
              "source_manifest": {"path": "~/proj/wt/data/example_source_manifest.yaml", "md5": _md5(manifest)}}
    return root, bundle, chunks, manifest, inputs


def test_the_hash_migration_reads_home_relative_paths(tmp_path, monkeypatch):
    root, bundle, chunks, manifest, inputs = _home_inputs(tmp_path, monkeypatch)
    inputs.pop("bundle_sha256")
    inputs["chunks"].pop("sha256")
    record = tmp_path / "X_provenance.yaml"
    record.write_text(yaml.safe_dump({"inputs": inputs}), encoding="utf-8")
    result = provenance.migrate_record_hashes(record)
    assert sorted(result["migrated"]) == ["inputs.bundle_md5", "inputs.chunks", "inputs.source_manifest"]
    monkeypatch.setenv("HOME", "/")
    result = provenance.migrate_record_hashes(record)
    assert result["migrated"] == [] and {s["why"] for s in result["skipped"]} == {
        "file absent", "bundle absent or no longer matches"}


def test_the_committed_version_of_a_home_relative_bundle_is_found_by_its_tail(tmp_path, monkeypatch):
    home = _home(tmp_path, monkeypatch)
    repo = _checkout(home / "proj" / "history")
    tail = Path("data/preprocessed/concatenated/X_preprocessed.txt")
    (repo / tail).parent.mkdir(parents=True)
    (repo / tail).write_text("committed bytes\n", encoding="utf-8")
    _git(repo, "add", tail.as_posix())
    _git(repo, "commit", "-q", "-m", "fixture bundle")
    monkeypatch.setattr(provenance, "_REPO_ROOT", repo)
    provenance.bundle_blob_history.cache_clear()
    try:
        found = provenance.bundle_bytes_for("~/proj/wt-gone/" + tail.as_posix(), sha256=_sha(repo / tail))
    finally:
        provenance.bundle_blob_history.cache_clear()
    assert found is not None and found[0] == b"committed bytes\n"


def test_the_declared_bundle_of_a_run_reads_a_home_relative_path(tmp_path, monkeypatch):
    from data_sheets_schema import corpus, verifiable
    root, bundle, chunks, manifest, inputs = _home_inputs(tmp_path, monkeypatch)
    record = provenance.record_path_for("EXAMPLE", "claudecode_api", "run1", root / "data/d4d_concatenated")
    record.parent.mkdir(parents=True)
    record.write_text(yaml.safe_dump({"inputs": inputs}), encoding="utf-8")
    monkeypatch.setattr(corpus, "root", lambda *a, **k: root)
    assert verifiable.declared_bundle("claudecode_api", "run1", "EXAMPLE") == bundle.resolve()
    monkeypatch.setenv("HOME", "/")
    assert verifiable.declared_bundle("claudecode_api", "run1", "EXAMPLE") is None


def _resume_spec(bundle: Path, chunks: Path, manifest: Path) -> SimpleNamespace:
    def identity(path):
        return {"path": str(path.resolve()), "sha256": _sha(path)}
    current = {"bundle": identity(bundle), "chunks": identity(chunks), "source_manifest": identity(manifest),
               "profile": {"name": "neutral", "digest_md5": "0" * 32}, "instruction": {"sha256": "0" * 64}}
    return SimpleNamespace(input_identity=lambda: current, condition="generic")


def test_a_resumed_run_matches_home_relative_inputs_and_refuses_unexpandable_ones(tmp_path, monkeypatch):
    from data_sheets_schema import api_runner
    from data_sheets_schema.usage_ledger import UsageLedgerError
    root, bundle, chunks, manifest, inputs = _home_inputs(tmp_path, monkeypatch)
    spec = _resume_spec(bundle, chunks, manifest)
    api_runner._require_recorded_inputs(spec, {"inputs": inputs})
    monkeypatch.setenv("HOME", "/")
    with pytest.raises(UsageLedgerError, match="generation input identity changed for bundle"):
        api_runner._require_recorded_inputs(spec, {"inputs": inputs})


@pytest.mark.parametrize("usable", [True, False])
def test_the_receipts_recompute_judges_against_the_recorded_chunk_manifest(tmp_path, monkeypatch, usable):
    from data_sheets_schema import api_runner, receipts
    root, bundle, chunks, manifest, inputs = _home_inputs(tmp_path, monkeypatch)
    seen = {}
    monkeypatch.setattr(receipts, "block_for", lambda *a, **kw: seen.update(kw) or {})
    if not usable:
        monkeypatch.setenv("HOME", "/")
    spec = SimpleNamespace(full_path=tmp_path / "X_d4d.yaml", core_path=tmp_path / "core" / "X_d4d.yaml",
                           project="EXAMPLE", bundle=bundle, writes_receipt=True, chunk_manifest=None)
    api_runner._receipts_block(spec, {"inputs": inputs})
    # Never a rediscovered sidecar: an unexpandable recorded manifest is none.
    assert seen["manifest"] == (chunks.resolve() if usable else None)
    assert seen["allow_manifest_discovery"] is False


def test_the_recorder_matches_a_home_relative_input_to_the_selected_file(tmp_path, monkeypatch):
    from data_sheets_schema.cli import provenance as recorder
    root, bundle, chunks, manifest, inputs = _home_inputs(tmp_path, monkeypatch)
    anchor = recorder._record_input_anchor(bundle, tmp_path)
    assert recorder._record_matches_input(inputs["bundle_path"], tmp_path, anchor)
    assert recorder._record_matches_input(str(bundle), tmp_path, anchor)          # as before
    assert not recorder._record_matches_input(inputs["chunks"]["path"], tmp_path, anchor)
    assert recorder._recorded_path(inputs["bundle_path"]) == bundle.resolve()
    monkeypatch.setenv("HOME", "/")
    assert recorder._recorded_path(inputs["bundle_path"]) is None
    assert not recorder._record_matches_input(inputs["bundle_path"], tmp_path, anchor)


def test_prompt_drift_and_pin_status_read_a_home_relative_prompt(tmp_path, monkeypatch):
    from data_sheets_schema import runs
    home = _home(tmp_path, monkeypatch)
    prompt = home / "prompts" / "example_prompt.md"
    prompt.parent.mkdir(parents=True)
    prompt.write_text("Fictional prompt text.\n", encoding="utf-8")
    record = {"prompts": {"files": [{"path": "~/prompts/example_prompt.md", "sha256": _sha(prompt)}]}}
    assert runs._prompt_files_drifted(record) is False
    prompt.write_text("Edited prompt text.\n", encoding="utf-8")
    assert runs._prompt_files_drifted(record) is True
    concat = tmp_path / "corpus"
    path = provenance.record_path_for("EXAMPLE", "claudecode_api", "run1", concat)
    path.parent.mkdir(parents=True)
    path.write_text(yaml.safe_dump(record), encoding="utf-8")
    status, detail = runs.canonical_prompt_status("claudecode_api", "run1", "EXAMPLE", concat)
    assert status == "unpinned" and str(prompt.resolve()) in detail and "~/" not in detail
    monkeypatch.setenv("HOME", "/")
    assert runs._prompt_files_drifted(record) is None


def test_the_sealed_binding_reads_a_home_relative_record_input(tmp_path, monkeypatch):
    from data_sheets_schema import native_attribution_results as replay
    from data_sheets_schema import native_supervisor_gates as gates
    root, bundle, chunks, manifest, inputs = _home_inputs(tmp_path, monkeypatch)
    assert gates.recorded_path_for_capture(inputs["bundle_path"]) == bundle.resolve()
    assert gates.recorded_path_for_capture(str(bundle)) == str(bundle)               # as before

    def binding(spec, record, registered):     # the frozen helper's comparison, through `Path`
        if Path(record["inputs"]["bundle_path"]).resolve() != Path(registered["bundle"]["path"]).resolve():
            raise ValueError("receipt source path differs from registration")

    registered = {"bundle": {"path": str(bundle)}}
    gates.receipt_binding(replay.Capture(tmp_path), None, {"inputs": inputs}, registered, binding)
    monkeypatch.setenv("HOME", "/")
    assert gates.recorded_path_for_capture(inputs["bundle_path"]) == inputs["bundle_path"]
    with pytest.raises(ValueError, match="differs from registration"):
        gates.receipt_binding(replay.Capture(tmp_path), None, {"inputs": inputs}, registered, binding)


def test_the_arm_comparison_reads_a_home_relative_bundle_in_the_selected_checkout(tmp_path, monkeypatch):
    from data_sheets_schema.evaluation.arm_comparison import bundle_drift
    root, bundle, chunks, manifest, inputs = _home_inputs(tmp_path, monkeypatch)
    result = bundle_drift({"inputs": {"bundle_path": inputs["bundle_path"], "bundle_md5": inputs["bundle_md5"]}},
                          root, recover=lambda *a, **k: None)
    assert result["disk_status"] == "match" and result["disk_md5"] == _md5(bundle)
    monkeypatch.setenv("HOME", "/")
    result = bundle_drift({"inputs": {"bundle_path": inputs["bundle_path"], "bundle_md5": inputs["bundle_md5"]}},
                          root, recover=lambda *a, **k: None)
    assert result["disk_status"] == "unknown" and "absolute-path resolution refused" in result["disk_reason"]


def test_the_replicate_chunk_texts_read_a_home_relative_bundle(tmp_path, monkeypatch):
    from data_sheets_schema import chunking, replicate_structure
    root, bundle, chunks, manifest, inputs = _home_inputs(tmp_path, monkeypatch)
    built = chunking.manifest_from_bytes(bundle.read_bytes(), bundle.name, chunking.DEFAULT_RULE)
    recorded = {"bundle_path": inputs["bundle_path"], "bundle_md5": inputs["bundle_md5"],
                "chunks": {"rule": chunking.DEFAULT_RULE, "chunk_count": built["chunk_count"],
                           "sha256": hashlib.sha256(chunking.dump_manifest(built).encode("utf-8")).hexdigest()}}
    texts, basis = replicate_structure.record_chunk_texts(recorded, tmp_path / "corpus")
    assert basis == "bundle on disk" and "".join(texts.values()) == bundle.read_text(encoding="utf-8")
    monkeypatch.setenv("HOME", "/")
    provenance.bundle_blob_history.cache_clear()
    texts, basis = replicate_structure.record_chunk_texts(recorded, tmp_path / "elsewhere")
    assert texts is None and "cannot be expanded here" in basis


def test_the_attainability_and_baseline_readers_take_a_home_relative_bundle(tmp_path, monkeypatch):
    import importlib.util
    from data_sheets_schema import attainability
    root, bundle, chunks, manifest, inputs = _home_inputs(tmp_path, monkeypatch)
    raw, basis = attainability.resolve_bytes(inputs["bundle_path"], md5=inputs["bundle_md5"])
    assert raw == bundle.read_bytes() and basis["source"] == "file on disk"
    script = Path(__file__).resolve().parents[1] / "scripts" / "recall_target_baseline.py"
    loaded = importlib.util.spec_from_file_location("recall_target_baseline_7057", script)
    baseline = importlib.util.module_from_spec(loaded)
    loaded.loader.exec_module(baseline)
    assert baseline.hashed_bundle(inputs, tmp_path / "corpus") == (bundle.read_bytes(), "bundle on disk")
    monkeypatch.setenv("HOME", "/")
    with pytest.raises(attainability.AttainabilityError, match="cannot be expanded here"):
        attainability.resolve_bytes(inputs["bundle_path"], md5=inputs["bundle_md5"])
    provenance.bundle_blob_history.cache_clear()
    raw, why = baseline.hashed_bundle(inputs, tmp_path / "corpus")
    assert raw is None and "cannot be expanded here" in why


def test_a_support_plan_refuses_a_home_relative_path_as_it_refuses_an_absolute_one(tmp_path, monkeypatch):
    from data_sheets_schema.support_plan import PlanError, _relative
    _home(tmp_path, monkeypatch)
    for value in ("~/proj/wt/data/x.txt", "/abs/data/x.txt"):
        with pytest.raises(PlanError, match="expected a repository-relative path"):
            _relative(tmp_path, value)


def _record_inputs_check(record: Path, root: Path, *selected: str) -> tuple[int, str]:
    """The release-series driver's own record-inputs code, run as the driver runs it."""
    import contextlib
    import io
    import os
    import sys
    script = Path(__file__).resolve().parents[1] / "scripts" / "adhoc" / "run_release_series_manifest_20261209.sh"
    text = script.read_text(encoding="utf-8")
    start = text.index("\nRECORD_INPUTS_PY='") + len("\nRECORD_INPUTS_PY='")
    code = text[start:text.index("'\n", start)]
    out, argv, cwd = io.StringIO(), sys.argv, Path.cwd()
    sys.argv = ["-c", str(record), *selected]
    try:
        os.chdir(root)
        with contextlib.redirect_stdout(out):
            exec(compile(code, "<record-inputs>", "exec"), {"__name__": "__main__"})
        status = 0
    except SystemExit as exc:
        status = exc.code
    finally:
        sys.argv = argv
        os.chdir(cwd)
    return status, out.getvalue()


def test_the_release_series_record_inputs_check_reads_home_relative_inputs(tmp_path, monkeypatch):
    root, bundle, chunks, manifest, inputs = _home_inputs(tmp_path, monkeypatch)
    record = tmp_path / "X_provenance.yaml"
    record.write_text(yaml.safe_dump({"inputs": inputs}), encoding="utf-8")
    selected = ("data/example_source_manifest.yaml", "data/EXAMPLE_bundle.txt", "data/EXAMPLE_bundle_chunks.yaml")
    status, out = _record_inputs_check(record, root, *selected)
    assert status == 0, out
    monkeypatch.setenv("HOME", "/")
    status, out = _record_inputs_check(record, root, *selected)
    assert status == 1 and "bundle: the record names ~/proj/wt/data/EXAMPLE_bundle.txt" in out


# --- the input writer is lexical: spelling kept, nothing resolved (D76) -----------

@pytest.mark.parametrize("rest", ["proj/wt/data/x.txt", "proj/wt/data/cohort source.txt", "x.txt"])
def test_an_input_under_the_home_is_spelled_by_replacing_the_home_prefix_alone(tmp_path, monkeypatch, rest):
    home = _home(tmp_path, monkeypatch)
    given = home.resolve() / rest
    spelled = provenance.home_relative_input(given)
    assert spelled == "~/" + rest
    # It reads back to exactly the string the recorder was given.
    assert str(provenance.recorded_input_path(spelled)) == str(given)
    assert provenance.home_relative_input(str(given)) == spelled


def test_an_input_spelled_with_an_up_step_keeps_its_absolute_spelling(tmp_path, monkeypatch):
    """The path-identity contract keeps a registered `link/../x` spelling; no
    reader expands a `~` remainder with `..`, so it stays absolute."""
    home = _home(tmp_path, monkeypatch)
    (home / "real" / "sub").mkdir(parents=True)
    (home / "link").symlink_to(home / "real" / "sub", target_is_directory=True)
    given = home / "link" / ".." / "x.txt"
    assert provenance.home_relative_input(given) == str(given)
    assert provenance.home_relative_input(str(given)) == str(given)


def test_an_input_spelled_through_a_link_into_the_home_keeps_its_absolute_spelling(tmp_path, monkeypatch):
    home = _home(tmp_path, monkeypatch)
    alias = tmp_path / "alias"
    alias.symlink_to(home, target_is_directory=True)
    given = alias / "proj" / "x.txt"
    assert provenance.home_relative_input(given) == str(given)


def test_an_input_under_a_home_link_inside_the_home_keeps_the_link_spelling(tmp_path, monkeypatch):
    """Spelled inside the home, it is recorded `~/…` as spelled; the hash, not
    the spelling, says which bytes the record read."""
    home = _home(tmp_path, monkeypatch)
    external = tmp_path / "external"
    external.mkdir()
    (home / "ext").symlink_to(external, target_is_directory=True)
    assert provenance.home_relative_input(home / "ext" / "x.txt") == "~/ext/x.txt"


@pytest.mark.parametrize("value", ["data/x.txt", "", "/elsewhere/data/x.txt"])
def test_an_input_not_under_the_home_is_spelled_as_given(tmp_path, monkeypatch, value):
    _home(tmp_path, monkeypatch)
    assert provenance.home_relative_input(value) == value


@pytest.mark.parametrize("home", ["/", "", "relative/home"])
def test_an_input_with_no_usable_home_is_spelled_as_given(tmp_path, monkeypatch, home):
    monkeypatch.setenv("HOME", home)
    given = str(tmp_path / "proj" / "x.txt")
    assert provenance.home_relative_input(given) == given


def test_an_input_pathlib_would_respell_is_spelled_as_given(tmp_path, monkeypatch):
    home = _home(tmp_path, monkeypatch)
    for given in (str(home) + "//proj/x.txt", str(home) + "/./proj/x.txt", str(home) + "/proj/"):
        assert provenance.home_relative_input(given) == given


def test_the_input_writer_and_the_spelling_comparison_resolve_nothing(tmp_path, monkeypatch):
    """A pure reader rechecks a completed capture without touching the original
    input paths; the comparison it uses must not resolve the selected path."""
    home = _home(tmp_path, monkeypatch)
    selected = str(home / "proj" / "wt" / "x.txt")
    original = Path.resolve
    forbidden = {selected}

    def checked(path, *args, **kwargs):
        if str(path) in forbidden:
            raise AssertionError("the selected input path was resolved")
        return original(path, *args, **kwargs)

    monkeypatch.setattr(Path, "resolve", checked)
    assert provenance.home_relative_input(selected) == "~/proj/wt/x.txt"
    assert provenance.same_recorded_input("~/proj/wt/x.txt", selected)
    assert not provenance.same_recorded_input("~/proj/wt/y.txt", selected)
