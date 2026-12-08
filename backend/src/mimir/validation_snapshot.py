"""Prepare bounded Git diffs and credential-free gate archives without running code."""

import hashlib
import json
import os
import subprocess
import tarfile
from pathlib import Path

from mimir.live_pipeline import robot_files
from mimir.source_memory import SECRET_MARKER, source_directory

MAX_DIFF_BYTES = 120_000
MAX_COPY_BYTES = 300_000_000
MAX_COPY_FILES = 20_000
EXCLUDED_DIRS = {".git", ".next", "dist", "build", "coverage", ".pytest_cache", "__pycache__"}
EXCLUDED_FILES = {".git", ".npmrc", ".pypirc", "id_rsa", "id_ed25519"}


def git_output(source: Path, args: list[str], limit: int = MAX_DIFF_BYTES) -> bytes:
    command = [
        "git",
        "-c",
        f"safe.directory={source}",
        "--no-optional-locks",
        "-C",
        str(source),
        *args,
    ]
    with subprocess.Popen(
        command,
        stdout=subprocess.PIPE,
        stderr=subprocess.DEVNULL,
        env={"PATH": "/usr/bin:/bin", "HOME": "/tmp", "GIT_CONFIG_NOSYSTEM": "1"},
    ) as process:
        assert process.stdout is not None
        data = process.stdout.read(limit + 1)
        if len(data) > limit:
            process.kill()
            process.wait()
            raise ValueError("Diff excede 120 KB")
        if process.wait(timeout=15) != 0:
            raise ValueError("Checkout Git com commit HEAD é obrigatório")
        return data


def git_diff(source: Path) -> str:
    data = git_output(
        source, ["diff", "--no-ext-diff", "--no-textconv", "--no-color", "HEAD", "--", "."]
    )
    untracked = git_output(source, ["ls-files", "--others", "--exclude-standard", "-z"])
    for entry in untracked.split(b"\0"):
        if not entry:
            continue
        relative = Path(os.fsdecode(entry))
        if relative.is_absolute() or any(
            part.startswith(".") or part == ".." for part in relative.parts
        ):
            raise ValueError("Diff inclui caminho oculto ou inválido")
        path = (source / relative).resolve()
        if not path.is_relative_to(source) or not path.is_file() or path.is_symlink():
            raise ValueError("Diff inclui arquivo inválido")
        raw = path.read_bytes()
        if len(raw) > MAX_DIFF_BYTES or b"\x00" in raw:
            raise ValueError("Arquivo novo binário ou grande demais")
        try:
            content = raw.decode("utf-8")
        except UnicodeDecodeError as exc:
            raise ValueError("Arquivo novo não é UTF-8") from exc
        name = relative.as_posix()
        data += (
            f"diff --git a/{name} b/{name}\nnew file mode 100644\n"
            f"--- /dev/null\n+++ b/{name}\n"
            + "".join(f"+{line}\n" for line in content.splitlines())
        ).encode()
        if len(data) > MAX_DIFF_BYTES:
            raise ValueError("Diff excede 120 KB")
    result = data.decode("utf-8", errors="replace")
    if not result.strip():
        raise ValueError("Checkout sem diff em relação ao HEAD")
    if SECRET_MARKER.search(result) or "-----BEGIN PRIVATE KEY-----" in result:
        raise ValueError("Diff contém possível segredo")
    return result


def write_archive(source: Path, destination: Path) -> None:
    files = size = 0
    with tarfile.open(destination, "w") as tar:
        for current, dirs, names in os.walk(source, followlinks=False):
            dirs[:] = [
                name
                for name in sorted(dirs)
                if name not in EXCLUDED_DIRS
                and (
                    not name.startswith(".")
                    or (Path(current).name == "node_modules" and name == ".bin")
                )
                and not (Path(current) / name).is_symlink()
            ]
            for name in sorted(names):
                path = Path(current) / name
                if name in EXCLUDED_FILES or name.startswith(".env") or not path.is_file():
                    continue
                if path.is_symlink() and path.parent.name != ".bin":
                    continue
                resolved = path.resolve()
                if not resolved.is_relative_to(source) or not resolved.is_file():
                    continue
                stat = resolved.stat()
                files += 1
                size += stat.st_size
                if files > MAX_COPY_FILES or size > MAX_COPY_BYTES:
                    raise ValueError("Checkout excede 20 mil arquivos ou 300 MB")
                if stat.st_size <= 100_000:
                    raw = path.read_bytes()
                    if SECRET_MARKER.search(raw.decode("utf-8", errors="ignore")):
                        continue
                member = tarfile.TarInfo(path.relative_to(source).as_posix())
                member.size = stat.st_size
                member.mode = 0o700 if stat.st_mode & 0o111 else 0o600
                with resolved.open("rb") as content:
                    tar.addfile(member, content)
    os.chmod(destination, 0o640)


def create_job(
    source_root: Path, spool: Path, execution_id: str, attempt: int, repositories: list[dict]
) -> tuple[str, str, dict]:
    archives = spool / "archives"
    jobs = spool / "jobs"
    if not archives.is_dir() or not jobs.is_dir():
        raise ValueError("Runner de gates indisponível")
    diffs = []
    created = []
    temporary = []
    try:
        for index, repo in enumerate(repositories):
            source = source_directory(source_root, repo["subpath"])
            diff = git_diff(source)
            diffs.append(f"# Repositório: {repo['name']}\n{diff}")
            archive = archives / f"{execution_id}-{attempt}-{index}.tar"
            temp = archive.with_suffix(".tmp")
            temporary.append(temp)
            write_archive(source, temp)
            repo["robot"] = bool(robot_files(source))
            if git_diff(source) != diff:
                raise ValueError("Checkout mudou durante a preparação; tente novamente")
            os.replace(temp, archive)
            created.append(archive)
            if sum(path.stat().st_size for path in created) > MAX_COPY_BYTES:
                raise ValueError("Snapshots combinados excedem 300 MB")
        combined = "\n".join(diffs)
        if len(combined.encode()) > MAX_DIFF_BYTES:
            raise ValueError("Diff combinado excede 120 KB")
        digest = hashlib.sha256(combined.encode()).hexdigest()
        job = {
            "execution_id": execution_id,
            "attempt": attempt,
            "repositories": [
                {"name": repo["name"], "robot": repo["robot"]} for repo in repositories
            ],
        }
        return combined, digest, job
    except Exception:
        for archive in created:
            archive.unlink(missing_ok=True)
        for path in temporary:
            path.unlink(missing_ok=True)
        raise


def publish_job(spool: Path, job: dict) -> None:
    name = f"{job['execution_id']}-{job['attempt']}.json"
    path = spool / "jobs" / name
    temp = path.with_suffix(".tmp")
    temp.write_text(json.dumps(job, ensure_ascii=False))
    os.chmod(temp, 0o640)
    os.replace(temp, path)
