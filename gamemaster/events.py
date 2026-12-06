"""What `--json` prints: one JSON object per line, so a front end never has to parse human text.

    {"event": "line",  "text": "..."}                         one line of a backend's output
    {"event": "stage", "index": 3, "total": 6, "name": "...", "percent": 92, "done": false}
    {"event": "error", "code": "no_xcode_account", "message": "..."}
    {"event": "done",  "code": 0}                             always the last line; the exit code

Other commands add their own events (detect, plan, doctor, requirement, work_folders, cleanup, cleaned).
Without --json nothing here changes the plain text output.
"""
import json
import re
import sys
import threading

# A backend (or ios_install, which runs as its own process) marks an error a front end can act on.
ERROR_MARK = "gamemaster-error:"

_STAGE = re.compile(r"\[(\d+)/(\d+)\]\s+(.*)")
_PERCENT = re.compile(r"(\d{1,3})%")


def parse_stage(text: str) -> dict | None:
    """The stage in a line like '[19:45:47] [3/6] shader split · splitting: 92%, ...', else None."""
    m = _STAGE.search(text)
    if not m:
        return None
    index, total, rest = int(m.group(1)), int(m.group(2)), m.group(3)
    name = re.split(r"\s+[·(…]|:", rest)[0].strip()
    done = "✓" in text[:m.start()]
    percent = 100 if done else None
    p = _PERCENT.search(rest)
    if p and not done:
        percent = min(int(p.group(1)), 100)
    return {"index": index, "total": total, "name": name, "percent": percent, "done": done}


class Sink:
    """Prints events as JSON lines, or, in plain mode, the human text the CLI always printed."""

    def __init__(self, json_mode: bool):
        self.json_mode = json_mode
        self.errors = 0                 # errors reported so far, so a generic one is only added when there is none
        self._lock = threading.Lock()   # a progress thread and the log lines share stdout: never mix two lines

    def event(self, event: str, /, **fields) -> None:
        if self.json_mode:
            with self._lock:
                print(json.dumps({"event": event, **fields}, ensure_ascii=False), flush=True)

    def line(self, text: str) -> None:
        marked = text.startswith(ERROR_MARK)
        if marked:
            self.errors += 1
        if not self.json_mode:
            if not marked:                           # the marker only duplicates the 'error:' line above it
                with self._lock:
                    print(text, flush=True)
            return
        if marked:
            code, _, message = text[len(ERROR_MARK):].strip().partition(": ")
            self.event("error", code=code, message=message)
            return
        self.event("line", text=text)
        stage = parse_stage(text)
        if stage:
            self.event("stage", **stage)

    def error(self, code: str, message: str) -> None:
        self.errors += 1
        if self.json_mode:
            self.event("error", code=code, message=message)
        else:
            with self._lock:
                print(f"error: {message}", file=sys.stderr)

    def text(self, message: str) -> None:
        """Human-only output (nothing in --json mode)."""
        if not self.json_mode:
            print(message)
