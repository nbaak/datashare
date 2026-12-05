import os
import shutil
from collections.abc import Iterator
from pathlib import Path

PART_SUFFIX = ".part"
MAX_NAME_BYTES = 240


def clean_part(part: str) -> str:
    part = part.replace("\x00", "").strip()
    if part in ("", "..", "."):
        raise ValueError("invalid path component")
    while len(part.encode("utf-8")) > MAX_NAME_BYTES:
        part = part[:-1]
    return part


def split_path(rel: str) -> list[str]:
    parts = [p for p in rel.replace("\\", "/").split("/") if p not in ("", ".")]
    return [clean_part(part) for part in parts]


def resolve(root: Path, rel: str) -> Path:
    path = root.joinpath(*split_path(rel)).resolve()
    if path != root and not path.is_relative_to(root):
        raise ValueError("path outside of data directory")
    return path


def unique_path(directory: Path, name: str) -> Path:
    target = directory / name
    if not target.exists():
        return target
    stem = Path(name).stem
    suffix = Path(name).suffix
    counter = 1
    while True:
        target = directory / f"{stem} ({counter}){suffix}"
        if not target.exists():
            return target
        counter += 1


def prepare_upload(root: Path, rel: str) -> Path:
    parts = split_path(rel)
    if not parts:
        raise ValueError("empty file name")
    parent = resolve(root, "/".join(parts[:-1]))
    parent.mkdir(parents=True, exist_ok=True)
    return unique_path(parent, parts[-1])


def list_dir(root: Path, rel: str) -> list[dict]:
    directory = resolve(root, rel)
    if not directory.is_dir():
        raise FileNotFoundError(rel)
    entries = []
    for entry in directory.iterdir():
        if entry.is_symlink() or entry.name.endswith(PART_SUFFIX):
            continue
        is_dir = entry.is_dir()
        if not is_dir and not entry.is_file():
            continue
        stat = entry.stat()
        entries.append(
            {
                "name": entry.name,
                "type": "dir" if is_dir else "file",
                "size": None if is_dir else stat.st_size,
                "mtime": stat.st_mtime,
            }
        )
    entries.sort(
        key=lambda item: (
            item["type"] != "dir",
            item["name"].lower() if item["type"] == "dir" else -item["mtime"],
        )
    )
    return entries


def find(root: Path, rel: str) -> Path:
    path = resolve(root, rel)
    if path == root or not path.exists() or path.name.endswith(PART_SUFFIX):
        raise FileNotFoundError(rel)
    return path


def delete(root: Path, rel: str) -> None:
    path = find(root, rel)
    if path.is_dir():
        shutil.rmtree(path)
    else:
        os.remove(path)


def iter_zip_entries(directory: Path) -> Iterator[tuple[Path, str, bool]]:
    base = directory.parent
    yield directory, directory.relative_to(base).as_posix(), True
    for current, dirnames, filenames in os.walk(directory):
        current_path = Path(current)
        dirnames[:] = [
            name for name in dirnames if not (current_path / name).is_symlink()
        ]
        for name in dirnames:
            path = current_path / name
            yield path, path.relative_to(base).as_posix(), True
        for name in filenames:
            path = current_path / name
            if path.is_symlink() or name.endswith(PART_SUFFIX):
                continue
            if not path.is_file() or not os.access(path, os.R_OK):
                continue
            yield path, path.relative_to(base).as_posix(), False
