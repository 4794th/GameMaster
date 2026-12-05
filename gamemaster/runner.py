"""Run backend steps one after another, tee their output to a log, stop at the first failure."""
import os
import signal
import subprocess
from collections.abc import Callable
from pathlib import Path

from .backends.base import Step


def _terminate(proc: subprocess.Popen) -> None:
    try:
        os.killpg(proc.pid, signal.SIGTERM)
    except ProcessLookupError:
        pass
    try:
        proc.wait(timeout=10)
    except subprocess.TimeoutExpired:
        os.killpg(proc.pid, signal.SIGKILL)
        proc.wait()


def run_steps(steps: list[Step], log_path: Path, on_line: Callable[[str], None]) -> int:
    """Returns the first non-zero exit code, 130 if interrupted, else 0."""
    log_path = Path(log_path)
    log_path.parent.mkdir(parents=True, exist_ok=True)
    with open(log_path, "a") as log:
        for step in steps:
            proc = subprocess.Popen(step.argv, cwd=step.cwd, env={**os.environ, **step.env},
                                    stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                                    text=True, start_new_session=True)
            try:
                for line in proc.stdout:
                    line = line.rstrip("\n")
                    log.write(line + "\n")
                    log.flush()
                    on_line(line)
                code = proc.wait()
            except KeyboardInterrupt:
                _terminate(proc)
                return 130
            if code != 0:
                return code
    return 0
