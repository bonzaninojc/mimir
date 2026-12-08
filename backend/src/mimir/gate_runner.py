"""Credential-free, network-disabled gate runner for bounded local snapshots.

Only this service executes repository code. The API writes typed jobs to a spool;
the runner writes results after dropping privileges for every gate subprocess.
"""

import json
import os
import re
import resource
import signal
import subprocess
import tarfile
import tempfile
import time
import uuid
from pathlib import Path

from mimir.live_pipeline import live_path, read_json, robot_files, write_json

SPOOL = Path(os.environ.get("MIMIR_GATE_SPOOL", "/gate-spool"))
MAX_COPY_FILES = 20_000
MAX_COPY_BYTES = 300_000_000
MAX_DIFF_BYTES = 120_000
MAX_LOG_BYTES = 64_000
GATE_TIMEOUT = 180
GATE_UID = 10002
SECRET_MARKER = re.compile(
    r"(?im)(?:password|secret|token|api[_-]?key|private[_-]?key)\s*[:=]\s*['\"]?[A-Za-z0-9_+/=-]{12,}|-----BEGIN (?:RSA |EC |OPENSSH )?PRIVATE KEY-----"
)


def touch_heartbeat() -> None:
    path = SPOOL / "runner-heartbeat"
    path.write_text(str(time.time()))
    os.chmod(path, 0o660)


def extract_snapshot(archive: Path, destination: Path) -> None:
    files = size = 0
    with tarfile.open(archive, "r") as tar:
        for member in tar:
            if not member.isfile():
                raise ValueError("Snapshot contém tipo de arquivo inválido")
            relative = Path(member.name)
            if relative.is_absolute() or any(part in {".", ".."} for part in relative.parts):
                raise ValueError("Snapshot contém caminho inválido")
            files += 1
            size += member.size
            if files > MAX_COPY_FILES or size > MAX_COPY_BYTES:
                raise ValueError("Snapshot excede os limites de arquivos ou tamanho")
            target = destination / relative
            target.parent.mkdir(parents=True, exist_ok=True)
            stream = tar.extractfile(member)
            if stream is None:
                raise ValueError("Snapshot inválido")
            with target.open("wb") as output:
                remaining = member.size
                while remaining:
                    chunk = stream.read(min(65536, remaining))
                    if not chunk:
                        raise ValueError("Snapshot incompleto")
                    output.write(chunk)
                    remaining -= len(chunk)
            os.chown(target, GATE_UID, GATE_UID)
            os.chmod(target, 0o700 if member.mode & 0o111 else 0o600)
    for current, _dirs, _files in os.walk(destination):
        os.chown(current, GATE_UID, GATE_UID)
        os.chmod(current, 0o700)


def gate_commands(workspace: Path) -> list[tuple[str, list[str] | None]]:
    robot_suites = robot_files(workspace)
    robot_gate = (
        [
            (
                "robot",
                [
                    "python3",
                    "-m",
                    "robot",
                    "--pythonpath",
                    ".",
                    "--outputdir",
                    str(workspace / ".robot-output"),
                    "--log",
                    "NONE",
                    "--report",
                    "NONE",
                    *robot_suites,
                ],
            )
        ]
        if robot_suites
        else []
    )
    if (workspace / "package.json").is_file():
        package = json.loads((workspace / "package.json").read_text())
        scripts = package.get("scripts", {})
        return [
            (gate, ["npm", "run", gate] if gate in scripts else None)
            for gate in ("build", "lint", "test")
        ] + robot_gate
    if (workspace / "pyproject.toml").is_file():
        return [
            ("build", ["python3", "-m", "compileall", "-q", "."]),
            ("lint", ["ruff", "check", "."]),
            ("test", ["pytest", "-q", "-p", "no:cacheprovider"]),
        ] + robot_gate
    return [(gate, None) for gate in ("build", "lint", "test")] + robot_gate


def drop_gate_privileges() -> None:
    os.setgroups([])
    os.setgid(GATE_UID)
    os.setuid(GATE_UID)
    os.setsid()
    resource.setrlimit(resource.RLIMIT_FSIZE, (MAX_LOG_BYTES, MAX_LOG_BYTES))
    resource.setrlimit(resource.RLIMIT_CORE, (0, 0))


def run_gate(
    name: str, args: list[str] | None, workspace: Path, execution_id: str, attempt: int
) -> dict:
    started = time.monotonic()
    if args is None:
        return {
            "gate": name,
            "status": "MISSING",
            "exit_code": None,
            "duration_ms": 0,
            "log": "Script obrigatório não encontrado no projeto.",
        }
    log_path = live_path(SPOOL, execution_id, attempt, "log")
    control = live_path(SPOOL, execution_id, attempt, "control.json")
    try:
        with log_path.open("wb") as log:
            log.write(f"\n[{workspace.name}] {name} iniciado\n".encode())
            log.flush()
            start_offset = log.tell()
            process = subprocess.Popen(
                args,
                cwd=workspace,
                stdout=log,
                stderr=subprocess.STDOUT,
                env={
                    "PATH": "/usr/local/bin:/usr/bin:/bin",
                    "HOME": str(workspace),
                    "TMPDIR": str(workspace),
                    "CI": "1",
                    "NO_COLOR": "1",
                },
                preexec_fn=drop_gate_privileges,
            )
            paused_since = None
            paused_total = 0.0
            while True:
                command = read_json(control).get("command")
                if command == "cancel":
                    os.killpg(process.pid, signal.SIGKILL)
                    process.wait()
                    raise JobCancelled
                if command == "pause" and paused_since is None and process.poll() is None:
                    os.killpg(process.pid, signal.SIGSTOP)
                    paused_since = time.monotonic()
                elif command != "pause" and paused_since is not None:
                    os.killpg(process.pid, signal.SIGCONT)
                    paused_total += time.monotonic() - paused_since
                    paused_since = None
                try:
                    code = process.wait(timeout=0.5)
                    break
                except subprocess.TimeoutExpired:
                    touch_heartbeat()
                    if (
                        paused_since is None
                        and time.monotonic() - started - paused_total >= GATE_TIMEOUT
                    ):
                        os.killpg(process.pid, signal.SIGKILL)
                        process.wait()
                        code = None
                        break
        with log_path.open("rb") as stream:
            stream.seek(start_offset)
            output = stream.read(MAX_LOG_BYTES).decode("utf-8", errors="replace")
        if code is None:
            output += "\nTempo limite de 180 segundos excedido."
        output = SECRET_MARKER.sub("[SEGREDO REDIGIDO]", output)
        return {
            "gate": name,
            "status": "PASSED" if code == 0 else "FAILED",
            "exit_code": code,
            "duration_ms": int((time.monotonic() - started - paused_total) * 1000),
            "log": output[-MAX_LOG_BYTES:],
        }
    except (OSError, subprocess.SubprocessError) as exc:
        return {
            "gate": name,
            "status": "FAILED",
            "exit_code": None,
            "duration_ms": int((time.monotonic() - started) * 1000),
            "log": f"Runner indisponível: {type(exc).__name__}",
        }


class JobCancelled(Exception):
    pass


def wait_for_resume(execution_id: str, attempt: int) -> None:
    control = live_path(SPOOL, execution_id, attempt, "control.json")
    while True:
        command = read_json(control).get("command")
        if command == "cancel":
            raise JobCancelled
        if command != "pause":
            return
        touch_heartbeat()
        time.sleep(0.5)


def process_job(job: dict) -> dict:
    execution_id = str(uuid.UUID(job["execution_id"]))
    attempt = int(job["attempt"])
    repositories = job["repositories"]
    if (
        not 1 <= attempt <= 3
        or not isinstance(repositories, list)
        or not 1 <= len(repositories) <= 5
    ):
        raise ValueError("Job inválido")
    gates = []
    progress = live_path(SPOOL, execution_id, attempt, "progress.json")
    with tempfile.TemporaryDirectory(prefix="mimir-gates-") as scratch:
        os.chmod(scratch, 0o711)
        (Path(scratch) / "logs").mkdir(mode=0o700)
        for index, entry in enumerate(repositories):
            wait_for_resume(execution_id, attempt)
            touch_heartbeat()
            archive = SPOOL / "archives" / f"{execution_id}-{attempt}-{index}.tar"
            if not archive.is_file():
                raise ValueError("Snapshot não encontrado")
            workspace = Path(scratch) / f"repo-{index}"
            workspace.mkdir()
            extract_snapshot(archive, workspace)
            touch_heartbeat()
            for gate, args in gate_commands(workspace):
                wait_for_resume(execution_id, attempt)
                write_json(
                    progress, {"repository": entry["name"], "gate": gate, "status": "RUNNING"}
                )
                result = run_gate(gate, args, workspace, execution_id, attempt)
                result["repository"] = entry["name"]
                gates.append(result)
                write_json(
                    progress,
                    {"repository": entry["name"], "gate": gate, "status": result["status"]},
                )
    return {"execution_id": execution_id, "attempt": attempt, "gates": gates}


def serve() -> None:
    jobs = SPOOL / "jobs"
    results = SPOOL / "results"
    for directory in (SPOOL, jobs, results, SPOOL / "archives", SPOOL / "live"):
        directory.mkdir(parents=True, exist_ok=True)
        os.chmod(directory, 0o770)
        os.chown(directory, 10001, 10001)
    while True:
        touch_heartbeat()
        for job_file in sorted(jobs.glob("*.json")):
            result_file = results / job_file.name
            if result_file.exists():
                job_file.unlink(missing_ok=True)
                continue
            job = {}
            try:
                job = json.loads(job_file.read_text())
                result = process_job(job)
            except JobCancelled:
                result = {
                    "execution_id": job_file.stem.rsplit("-", 1)[0],
                    "attempt": int(job_file.stem.rsplit("-", 1)[1]),
                    "cancelled": True,
                    "gates": [],
                }
            except Exception as exc:
                result = {
                    "execution_id": job_file.stem.rsplit("-", 1)[0],
                    "attempt": int(job_file.stem.rsplit("-", 1)[1]),
                    "gates": [
                        {
                            "repository": "",
                            "gate": "snapshot",
                            "status": "FAILED",
                            "exit_code": None,
                            "duration_ms": 0,
                            "log": str(exc)[:500],
                        }
                    ],
                }
            temp = result_file.with_suffix(".tmp")
            temp.write_text(json.dumps(result, ensure_ascii=False))
            os.chmod(temp, 0o660)
            os.replace(temp, result_file)
            for index in range(len(job.get("repositories", []))):
                (
                    SPOOL / "archives" / f"{result['execution_id']}-{result['attempt']}-{index}.tar"
                ).unlink(missing_ok=True)
            job_file.unlink(missing_ok=True)
        time.sleep(2)


if __name__ == "__main__":
    serve()
