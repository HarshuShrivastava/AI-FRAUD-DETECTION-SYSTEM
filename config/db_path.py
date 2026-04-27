from __future__ import annotations

import os
import shutil
from pathlib import Path


def _can_write_path(path: Path) -> bool:
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
    except OSError:
        return False

    try:
        if path.exists():
            with open(path, "ab"):
                pass
        else:
            with open(path, "ab"):
                pass
            path.unlink(missing_ok=True)

        probe = path.parent / ".sqlite_write_probe"
        with open(probe, "wb") as handle:
            handle.write(b"1")
        probe.unlink(missing_ok=True)
        return True
    except OSError:
        return False


def resolve_sqlite_path(base_dir: Path) -> Path:
    env_path = os.getenv("SQLITE_PATH")
    if env_path:
        return Path(env_path)

    default_path = base_dir / "db.sqlite3"
    if _can_write_path(default_path):
        return default_path

    fallback_dir = base_dir / ".runtime"
    fallback_dir.mkdir(parents=True, exist_ok=True)
    fallback_path = fallback_dir / "db.sqlite3"

    if default_path.exists() and not fallback_path.exists():
        try:
            shutil.copy2(default_path, fallback_path)
        except OSError:
            pass

    return fallback_path
