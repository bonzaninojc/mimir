"""Bounded spool protocol shared by the API and the isolated gate runner."""

import json
import os
import re
from datetime import UTC, datetime
from pathlib import Path

SECRET_MARKER = re.compile(
    r"(?im)(?:password|secret|token|api[_-]?key|private[_-]?key)\s*[:=]\s*['\"]?[A-Za-z0-9_+/=-]{12,}|-----BEGIN (?:RSA |EC |OPENSSH )?PRIVATE KEY-----"
)


def live_path(spool: Path, execution_id: str, attempt: int, suffix: str) -> Path:
    return spool / "live" / f"{execution_id}-{attempt}.{suffix}"


def write_json(path: Path, value: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(path.suffix + ".tmp")
    temporary.write_text(json.dumps(value, ensure_ascii=False))
    os.chmod(temporary, 0o660)
    os.replace(temporary, path)


def read_json(path: Path) -> dict:
    try:
        value = json.loads(path.read_text())
        return value if isinstance(value, dict) else {}
    except (OSError, ValueError):
        return {}


def log_tail(path: Path) -> str:
    try:
        with path.open("rb") as stream:
            stream.seek(0, os.SEEK_END)
            stream.seek(max(0, stream.tell() - 65_536))
            data = stream.read(65_536)
    except OSError:
        return ""
    return SECRET_MARKER.sub("[SEGREDO REDIGIDO]", data.decode("utf-8", errors="replace"))


def utc(value: datetime) -> datetime:
    return value.replace(tzinfo=UTC) if value.tzinfo is None else value.astimezone(UTC)


def robot_files(workspace: Path) -> list[str]:
    excluded = {"node_modules", ".git", ".venv", "venv", "dist", "build", ".next"}
    suites = []
    for current, dirs, names in os.walk(workspace):
        dirs[:] = [name for name in dirs if name not in excluded and not name.startswith(".")]
        for name in names:
            if name.endswith(".robot") and not name.startswith("__"):
                suites.append(str((Path(current) / name).relative_to(workspace)))
                if len(suites) > 100:
                    raise ValueError("Mais de 100 suítes Robot Framework")
    return sorted(suites)
