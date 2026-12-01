"""Tidy a Toolbox folder: removes the __pycache__ folders (and loose .pyc files) Python makes when Toolbox runs from its source.
They are rebuilt by themselves the next time Toolbox starts, so nothing is lost; the folder just goes back to its real size.

  python clean_cache.py                this folder (the one the script is in)
  python clean_cache.py "D:\\toolbox"   another folder (all the folders inside it too)
  python clean_cache.py --dry-run      only count, change nothing
"""
import os
import shutil
import sys
from pathlib import Path


def count_files(root):
    return sum(len(names) for _d, _dirs, names in os.walk(root))


def find_cache(root):
    """([__pycache__ folders], [loose .pyc files outside them]) below root."""
    folders, loose = [], []
    for dirpath, dirs, names in os.walk(root):
        for d in list(dirs):
            if d == "__pycache__":
                folders.append(Path(dirpath) / d)
                dirs.remove(d)                                  # (its insides are counted with it)
        loose += [Path(dirpath) / n for n in names if n.lower().endswith((".pyc", ".pyo"))]
    return folders, loose


def clean(root, dry_run=False):
    """Returns (files before, files after, folders removed, bytes freed)."""
    root = Path(root)
    if not root.is_dir():
        raise SystemExit(f"{root} is not a folder.")
    before = count_files(root)
    folders, loose = find_cache(root)
    freed = 0
    for f in folders:
        for dirpath, _dirs, names in os.walk(f):
            freed += sum((Path(dirpath) / n).stat().st_size for n in names if (Path(dirpath) / n).exists())
    freed += sum(p.stat().st_size for p in loose if p.exists())
    if not dry_run:
        for f in folders:
            shutil.rmtree(f, ignore_errors=True)
        for p in loose:
            try:
                p.unlink()
            except OSError:
                pass
    after = before if dry_run else count_files(root)
    return before, after, len(folders), freed


def main(argv):
    dry = "--dry-run" in argv
    args = [a for a in argv if not a.startswith("--")]
    root = Path(args[0]) if args else Path(__file__).resolve().parent
    before, after, n, freed = clean(root, dry)
    mb = freed / (1024 * 1024)
    if dry:
        print(f"{root}: {before} files, of which the cache is in {n} folder(s) ({mb:.1f} MB). Nothing was changed.")
    else:
        print(f"{root}: {n} cache folder(s) removed ({mb:.1f} MB). Files: {before} -> {after}.")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
