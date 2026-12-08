"""Bounded, read-only indexing of explicitly mapped local repositories."""

import hashlib
import os
import re
from pathlib import Path

from mimir.integrations import IntegrationError

EXCLUDED_DIRS = {
    ".git",
    ".next",
    ".venv",
    "node_modules",
    "dist",
    "build",
    "coverage",
    "target",
    "vendor",
    "__pycache__",
    ".pytest_cache",
    ".mypy_cache",
    ".idea",
}
EXCLUDED_NAMES = {
    ".env",
    ".env.local",
    ".npmrc",
    ".pypirc",
    "id_rsa",
    "id_ed25519",
    "package-lock.json",
    "pnpm-lock.yaml",
    "yarn.lock",
    "poetry.lock",
    "uv.lock",
}
SUFFIXES = {
    ".py",
    ".ts",
    ".tsx",
    ".js",
    ".jsx",
    ".go",
    ".rs",
    ".java",
    ".kt",
    ".cs",
    ".rb",
    ".php",
    ".md",
    ".toml",
    ".json",
    ".yaml",
    ".yml",
    ".sql",
    ".sh",
    ".css",
    ".html",
}
SECRET_MARKER = re.compile(
    r"(?im)(?:password|secret|token|api[_-]?key|private[_-]?key)\s*[:=]\s*['\"]?[A-Za-z0-9_+/=-]{12,}|-----BEGIN (?:RSA |EC |OPENSSH )?PRIVATE KEY-----"
)
MAX_FILES = 500
MAX_BYTES = 2_000_000
MAX_FILE_BYTES = 100_000


def source_directory(root: Path, subpath: str) -> Path:
    if (
        not subpath
        or len(subpath) > 255
        or any(
            not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._-]*", part) or part in {".", ".."}
            for part in subpath.split("/")
        )
    ):
        raise IntegrationError("Informe uma pasta relativa válida dentro de repositories/", 422)
    base = root.resolve()
    chosen = (base / subpath).resolve()
    if not chosen.is_relative_to(base) or not chosen.is_dir():
        raise IntegrationError("Pasta local do repositório não encontrada", 422)
    return chosen


def scan_repository(root: Path, subpath: str) -> list[dict]:
    source = source_directory(root, subpath)
    found: list[dict] = []
    total = 0
    for current, dirs, files in os.walk(source, followlinks=False):
        dirs[:] = sorted(
            d
            for d in dirs
            if d not in EXCLUDED_DIRS
            and not d.startswith(".")
            and not (Path(current) / d).is_symlink()
        )
        for name in sorted(files):
            if len(found) >= MAX_FILES or total >= MAX_BYTES:
                return found
            path = Path(current) / name
            if (
                name in EXCLUDED_NAMES
                or name.startswith(".")
                or path.suffix.lower() not in SUFFIXES
                or path.is_symlink()
            ):
                continue
            if not path.resolve().is_relative_to(source):
                continue
            try:
                size = path.stat().st_size
                if size > MAX_FILE_BYTES or size > MAX_BYTES - total:
                    continue
                raw = path.read_bytes()
                if b"\x00" in raw:
                    continue
                content = raw.decode("utf-8")
            except (OSError, UnicodeDecodeError):
                continue
            if SECRET_MARKER.search(content):
                continue
            total += len(raw)
            found.append(
                {
                    "path": path.relative_to(source).as_posix(),
                    "sha256": hashlib.sha256(raw).hexdigest(),
                    "language": path.suffix.lower().removeprefix("."),
                    "excerpt": content[:4000],
                }
            )
    return found
