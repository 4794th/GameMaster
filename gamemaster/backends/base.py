"""What every backend produces: argv lists to run, never shell strings."""
from dataclasses import dataclass, field
from pathlib import Path
from typing import Protocol

from ..targets import Target


@dataclass
class Step:
    argv: list[str]
    cwd: Path
    env: dict[str, str] = field(default_factory=dict)


class Backend(Protocol):
    def plan(self, src: Path, target: Target, out: Path, name: str, keys: Path | None) -> list[Step]:
        """`out` is the folder the finished app goes into."""
        ...
