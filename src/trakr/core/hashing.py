from __future__ import annotations

import hashlib
from collections.abc import Callable
from pathlib import Path

CHUNK_SIZE = 8192


def hash_file(path: str) -> str:
    """Compute SHA256 hash of a local file, reading in chunks."""
    sha = hashlib.sha256()
    with open(path, "rb") as f:
        while chunk := f.read(CHUNK_SIZE):
            sha.update(chunk)
    return f"sha256:{sha.hexdigest()}"


def hash_file_with_progress(
    path: str,
    progress_callback: Callable[[int], None] | None = None,
) -> str:
    """Compute SHA256 hash, calling progress_callback(bytes_read) after each chunk.

    Use this when you want to drive a progress bar for large files.
    """
    sha = hashlib.sha256()
    with open(path, "rb") as f:
        while chunk := f.read(CHUNK_SIZE):
            sha.update(chunk)
            if progress_callback is not None:
                progress_callback(len(chunk))
    return f"sha256:{sha.hexdigest()}"


def file_size(path: str) -> int:
    return Path(path).stat().st_size
