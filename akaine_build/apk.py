"""Shared hashing, path safety, and APK signature helpers for akaine_build."""

from __future__ import annotations

import hashlib
from pathlib import Path


COPY_BUFFER = 4 * 1024 * 1024
ROOT = Path(__file__).resolve().parents[1]


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(COPY_BUFFER), b""):
            digest.update(block)
    return digest.hexdigest()


def sha256_stream(stream) -> str:
    digest = hashlib.sha256()
    for block in iter(lambda: stream.read(COPY_BUFFER), b""):
        digest.update(block)
    return digest.hexdigest()


def is_v1_signature(name: str) -> bool:
    upper = name.upper()
    if not upper.startswith("META-INF/"):
        return False
    leaf = upper.rsplit("/", 1)[-1]
    return leaf == "MANIFEST.MF" or leaf.endswith((".SF", ".RSA", ".DSA", ".EC"))


def is_signature_metadata(name: str) -> bool:
    # APKPure's source-stamp certificate no longer describes an operator-signed APK.
    return name == "stamp-cert-sha256" or is_v1_signature(name)


def checked_path(value, *, fresh: bool = False) -> Path:
    path = Path(value)
    if ".." in path.parts:
        raise ValueError("Input/output path traversal is not allowed")
    path = path.absolute()
    for current in (path, *path.parents):
        if current.is_symlink() or current.exists() and getattr(current.stat(), "st_file_attributes", 0) & 1024:
            raise ValueError("Input/output symlinks and junctions are not allowed")
    if fresh:
        if path.exists():
            raise ValueError("Input preparation requires a fresh output directory")
    elif not path.is_file():
        raise ValueError("A regular input/tool file is required")
    return path
