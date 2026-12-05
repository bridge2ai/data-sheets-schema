"""#6559: the same bytes in a new file are still the saved evidence."""
import os
from pathlib import Path
import shutil

import pytest

from data_sheets_schema.native_attribution_results import Capture
from data_sheets_schema.native_path_identity import saved_file_unchanged


def replace_with_copies(result, root):
    """Put each captured file under root in a new file, as a restore or a plain copy does."""
    paths = [Path(path) for path in result['captured_files'] if Path(path).is_relative_to(root)]
    for path in paths:
        copy = path.with_name(path.name + '.copy')
        shutil.copyfile(path, copy)
        copy.chmod(path.stat().st_mode)
        os.utime(copy, (1, 1))
        copy.replace(path)
    return len(paths)


@pytest.fixture
def saved(tmp_path):
    path = tmp_path / 'record.yaml'
    path.write_text('id: x\n')
    snapshot = Capture(tmp_path)
    return path, snapshot.metadata[str(snapshot.path(path))]


def test_copied_file_needs_a_checked_hash(saved, tmp_path):
    path, metadata = saved
    assert saved_file_unchanged(path, metadata, hashed=False)
    assert replace_with_copies({'captured_files': {str(path): {}}}, tmp_path) == 1
    assert saved_file_unchanged(path, metadata, hashed=True)
    assert not saved_file_unchanged(path, metadata, hashed=False)


def test_added_link_size_or_missing_file_is_refused(saved, tmp_path):
    path, metadata = saved
    os.link(path, tmp_path / 'alias')
    assert not saved_file_unchanged(path, metadata, hashed=True)
    (tmp_path / 'alias').unlink()
    path.write_text('id: longer\n')
    assert not saved_file_unchanged(path, metadata, hashed=True)
    path.unlink()
    assert not saved_file_unchanged(path, metadata, hashed=True)
    assert saved_file_unchanged(path, {'exists': False, 'regular': False}, hashed=False)
    path.symlink_to(tmp_path / 'nowhere')
    assert not saved_file_unchanged(path, {'exists': False, 'regular': False}, hashed=False)


@pytest.mark.parametrize('hashed', [False, True])
def test_symlink_or_directory_in_its_place_is_refused(saved, tmp_path, hashed):
    path, metadata = saved
    path.rename(tmp_path / 'moved.yaml')
    path.symlink_to(tmp_path / 'moved.yaml')
    assert not saved_file_unchanged(path, metadata, hashed=hashed)
    path.unlink()
    path.mkdir()
    assert not saved_file_unchanged(path, metadata, hashed=hashed)


def test_symlink_in_the_path_is_refused(tmp_path):
    folder = tmp_path / 'run'
    folder.mkdir()
    path = folder / 'record.yaml'
    path.write_text('id: x\n')
    snapshot = Capture(tmp_path)
    metadata = snapshot.metadata[str(snapshot.path(path))]
    folder.rename(tmp_path / 'moved')
    folder.symlink_to(tmp_path / 'moved')
    assert not saved_file_unchanged(path, metadata, hashed=True)


def test_directory_only_has_to_be_one(tmp_path):
    directory = tmp_path / 'cli_config'
    directory.mkdir()
    snapshot = Capture(tmp_path)
    metadata = snapshot.metadata[str(snapshot.path(directory))]
    (directory / '.DS_Store').write_text('')
    os.utime(directory, (1, 1))
    assert saved_file_unchanged(directory, metadata, hashed=False)
    shutil.rmtree(directory)
    directory.write_text('')
    assert not saved_file_unchanged(directory, metadata, hashed=False)
