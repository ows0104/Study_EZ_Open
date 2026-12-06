"""material-links/1 (docs/changes/2026-12-06-material-hardlinks): a stage's work folder shares the run's material.

Every stage used to copy material/ (page images, PDFs) into its own work folder: one run of 80 stages held 80
copies, 1-3 GB a lecture. A hard link is the same file under another name: nothing is copied, and the checks that
compare content hashes (`inventory`, `tree_hashes`) read it as before.

One file, many names: a write through any name changes all of them. Linked files are therefore made read-only, so
a worker cannot edit the original through its own folder; `Model changed original material` still checks afterwards.
Where a link cannot be made (another volume, the 1023-name limit) the file is copied as before.
`STUDYEZ_MATERIAL_COPY=1` turns linking off.
"""
import os
import shutil
import stat
import sys


def _writable(path):
    try:
        os.chmod(path, stat.S_IWRITE | stat.S_IREAD)
    except OSError:
        pass


def link_file(src, dst):
    """`dst` becomes another name of `src` (or a copy where that cannot be). An existing `dst` is replaced, never
    written through: it may be a name of some other file."""
    if os.path.lexists(dst):
        _writable(dst)
        os.unlink(dst)
    if os.environ.get('STUDYEZ_MATERIAL_COPY') == '1':
        return shutil.copy2(src, dst)
    try:
        os.chmod(src, stat.S_IREAD)
        os.link(src, dst)
    except OSError:
        shutil.copy2(src, dst)
    return dst


def link_tree(src, dst, dirs_exist_ok=False):
    """shutil.copytree whose files are hard links."""
    return shutil.copytree(src, dst, copy_function=link_file, dirs_exist_ok=dirs_exist_ok)


def remove_tree(path, ignore_errors=False):
    """shutil.rmtree that also removes read-only names (Windows refuses them otherwise)."""
    def retry(func, target, _):
        _writable(target)
        func(target)
    key = 'onexc' if sys.version_info >= (3, 12) else 'onerror'
    try:
        shutil.rmtree(path, **{key: retry})
    except OSError:
        if not ignore_errors:
            raise


def write_bytes(path, data):
    """Write a material file that may already have other names. Same content: nothing is written (a resumed run
    renders the same pages again). Other content: this name gets a new file; the other names keep theirs."""
    path = os.fspath(path)
    if os.path.exists(path):
        with open(path, 'rb') as f:
            if f.read() == data:
                return
        _writable(path)
        os.unlink(path)
    with open(path, 'wb') as f:
        f.write(data)


def write_text(path, text):
    """Path.write_text(text, encoding='utf-8') through write_bytes (the platform's line ending, as before)."""
    write_bytes(path, text.replace(chr(10), os.linesep).encode('utf-8'))
