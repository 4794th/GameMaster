import os
import time
from pathlib import Path

from gamemaster.backends.base import Step
from gamemaster.runner import run_steps


def step(*argv, cwd=None):
    return Step(list(argv), cwd or Path.cwd())


def test_lines_logged_and_streamed(tmp_path):
    seen, log = [], tmp_path / "logs/game.log"
    code = run_steps([step("echo", "hello world")], log, seen.append)
    assert code == 0
    assert seen == ["hello world"]
    assert log.read_text() == "hello world\n"


def test_stops_at_first_failure(tmp_path):
    seen = []
    code = run_steps([step("sh", "-c", "echo one; exit 3"), step("echo", "never")],
                     tmp_path / "g.log", seen.append)
    assert code == 3
    assert seen == ["one"]


def test_step_env_is_applied(tmp_path):
    seen = []
    s = Step(["sh", "-c", "echo $GM_TEST"], Path.cwd(), {"GM_TEST": "yes"})
    run_steps([s], tmp_path / "g.log", seen.append)
    assert seen == ["yes"]


def test_interrupt_terminates_child(tmp_path):
    pids = []

    def on_line(line):
        pids.append(int(line))
        raise KeyboardInterrupt

    code = run_steps([step("sh", "-c", "echo $$; sleep 30")], tmp_path / "g.log", on_line)
    assert code == 130
    time.sleep(0.2)
    try:
        os.kill(pids[0], 0)
        alive = True
    except ProcessLookupError:
        alive = False
    assert not alive
