"""Which outputs are valid for which input."""
from enum import Enum

from .detect import InputKind
from .errors import GameMasterError


class Target(Enum):
    MAC = "mac"
    IOS = "ios"


def allowed_targets(kind: InputKind, engine: str = "default") -> set[Target]:
    if kind == InputKind.REPACK:
        return set()            # a container: unpack it first, then build what is inside
    if kind == InputKind.WINDOWS:
        return {Target.MAC}
    if kind in (InputKind.SWITCH1, InputKind.DUMP):
        return {Target.MAC, Target.IOS}
    if kind == InputKind.SWITCH2:
        return {Target.MAC, Target.IOS} if engine == "nx2apple" else {Target.MAC}
    return set()


def check_target(kind: InputKind, target: Target, engine: str = "default") -> None:
    if target in allowed_targets(kind, engine):
        return
    if kind == InputKind.UNKNOWN:
        raise GameMasterError("input not recognised: expected a FreeArc repack folder, a Windows game folder, "
                              ".nsp/.xci or .nup, or a Switch game extracted into folders (exefs/romfs), and "
                              "not a mix of them", "input_unrecognised")
    if kind == InputKind.REPACK:
        raise GameMasterError("a repack has to be unpacked first: run `gamemaster extract <repack> --name <name>`, "
                              "then build the folder it reports", "unpack_first")
    if kind == InputKind.WINDOWS:
        raise GameMasterError("a Windows game can only be built for Mac: "
                              "iPhone/iPad cannot run Wine or Game Porting Toolkit", "windows_to_ios")
    raise GameMasterError(f"{kind.value} input cannot be built for {target.value} "
                          f"with the {engine} engine (try --engine nx2apple)", "target_unavailable")
