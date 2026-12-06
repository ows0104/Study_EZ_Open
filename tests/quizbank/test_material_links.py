"""material-links/1: a stage's work folder holds the run's material as hard links, not copies."""
import os

import pytest

from quizbank import material_links as m


def tree(tmp_path):
    src = tmp_path / 'material'
    (src / 'sub').mkdir(parents=True)
    (src / 'S1-0001.png').write_bytes(b'page one')
    (src / 'sub' / 'S1.pdf').write_bytes(b'%PDF source')
    return src


def test_link_tree_shares_the_file_and_keeps_the_content(tmp_path):
    src = tree(tmp_path)
    dst = m.link_tree(src, tmp_path / 'work' / 'material')
    for name in ('S1-0001.png', 'sub/S1.pdf'):
        assert (dst / name).read_bytes() == (src / name).read_bytes()
        assert os.path.samefile(src / name, dst / name) and os.stat(src / name).st_nlink == 2
        assert not (dst / name).is_symlink()


def test_a_linked_name_cannot_be_written_through(tmp_path):
    src = tree(tmp_path)
    dst = m.link_tree(src, tmp_path / 'work' / 'material')
    with pytest.raises(PermissionError):
        (dst / 'S1-0001.png').write_bytes(b'changed by a worker')
    assert (src / 'S1-0001.png').read_bytes() == b'page one'


def test_an_existing_name_is_replaced_not_written_through(tmp_path):
    src = tree(tmp_path)
    other = tmp_path / 'other.png'
    other.write_bytes(b'another file')
    dst = tmp_path / 'batch'
    dst.mkdir()
    os.link(other, dst / 'S1-0001.png')
    (dst / 'stimulus-new.png').write_bytes(b'made by this batch')
    m.link_tree(src, dst, dirs_exist_ok=True)
    assert (dst / 'S1-0001.png').read_bytes() == b'page one' and other.read_bytes() == b'another file'
    assert (dst / 'stimulus-new.png').read_bytes() == b'made by this batch'


def test_copy_when_linking_is_turned_off_or_fails(tmp_path, monkeypatch):
    src = tree(tmp_path)
    monkeypatch.setenv('STUDYEZ_MATERIAL_COPY', '1')
    off = m.link_tree(src, tmp_path / 'off')
    assert os.stat(off / 'S1-0001.png').st_nlink == 1 and (off / 'S1-0001.png').read_bytes() == b'page one'
    monkeypatch.delenv('STUDYEZ_MATERIAL_COPY')

    def refuse(*_):
        raise OSError('too many links')
    monkeypatch.setattr(os, 'link', refuse)
    failed = m.link_tree(src, tmp_path / 'failed')
    assert not os.path.samefile(src / 'S1-0001.png', failed / 'S1-0001.png')
    assert (failed / 'sub' / 'S1.pdf').read_bytes() == b'%PDF source'


def test_remove_tree_removes_read_only_names_and_leaves_the_original(tmp_path):
    src = tree(tmp_path)
    dst = m.link_tree(src, tmp_path / 'early')
    m.remove_tree(dst)
    assert not dst.exists() and (src / 'S1-0001.png').read_bytes() == b'page one'


def test_inventory_accepts_linked_material(tmp_path):
    from runner import root_native_json as n
    src = tree(tmp_path)
    dst = m.link_tree(src, tmp_path / 'work' / 'material')
    assert n.inventory(dst) == n.inventory(src)


def test_rewriting_a_linked_file_skips_same_content_and_never_changes_other_names(tmp_path):
    src = tree(tmp_path)
    dst = m.link_tree(src, tmp_path / 'work' / 'material')
    m.write_bytes(src / 'S1-0001.png', b'page one')
    assert os.path.samefile(src / 'S1-0001.png', dst / 'S1-0001.png')
    m.write_bytes(src / 'S1-0001.png', b'page one, rendered differently')
    assert (dst / 'S1-0001.png').read_bytes() == b'page one'
    assert (src / 'S1-0001.png').read_bytes() == b'page one, rendered differently'


def test_write_text_matches_path_write_text(tmp_path):
    m.write_text(tmp_path / 'a.md', 'one\ntwo')
    (tmp_path / 'b.md').write_text('one\ntwo', encoding='utf-8')
    assert (tmp_path / 'a.md').read_bytes() == (tmp_path / 'b.md').read_bytes()
