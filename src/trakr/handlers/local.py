from __future__ import annotations

import os
from collections.abc import Callable

from trakr.core.hashing import file_size, hash_file, hash_file_with_progress


def get_artifact_info(
    path: str,
    progress_callback: Callable[[int], None] | None = None,
) -> dict:
    """Return hash and size for a local file.

    Args:
        path: Filesystem path.
        progress_callback: Optional callback receiving bytes-read per chunk;
                           enables progress bar rendering in the CLI layer.
    """
    if not os.path.exists(path):
        raise FileNotFoundError(f"Artifact not found: {path}")

    if progress_callback is None:
        return {"hash": hash_file(path), "size": file_size(path)}

    size = file_size(path)
    digest = hash_file_with_progress(path, progress_callback=progress_callback)
    return {"hash": digest, "size": size}
