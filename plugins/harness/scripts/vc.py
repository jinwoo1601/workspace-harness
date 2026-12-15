import importlib.util
import os
import re
import sys
from pathlib import Path

from common import Refusal

OPERATIONS = ("main_checkout", "gate", "record", "unstage", "place", "vacant", "cut", "drop",
              "clear_copy", "pending", "tree_head", "rewind", "commit", "head", "landed", "heads",
              "trees", "keep_reason", "remove_tree", "handoff", "spend_handoff",
              "view", "landing", "on_main",
              "contract", "landing_call", "memory_trees", "short", "branch", "home",
              "pending_paths", "land_tree")
PLUGIN = Path(__file__).resolve().parents[1]
PLASTIC_ENV = "HARNESS_PLASTIC"
PLASTIC_MODULE = "vc_plastic"
ABSENT = ("missing plugin: harness-plastic, the Plastic side of the version-control seam "
          "(System plastic); enable it for this project")
LOADED = {}


def version_key(folder):
    return tuple(int(number) for number in re.findall(r"\d+", folder.parent.name))


def plastic_folder():
    configured = os.environ.get(PLASTIC_ENV)
    if configured:
        return Path(configured)
    cached = sorted(PLUGIN.parent.parent.glob("harness-plastic/*/scripts"), key=version_key,
                    reverse=True)
    for folder in [PLUGIN.parent / "harness-plastic" / "scripts", *cached]:
        if (folder / f"{PLASTIC_MODULE}.py").is_file():
            return folder
    return None


def checked(side, where):
    missing = [name for name in OPERATIONS if not callable(getattr(side, name, None))]
    if missing:
        raise Refusal(f"missing operation: {missing[0]} in {where}; the harness plugin and the "
                      f"side it loads are out of step")
    if not isinstance(getattr(side, "CHANGE", None), str):
        raise Refusal(f"missing operation: CHANGE in {where}; the harness plugin and the side it "
                      f"loads are out of step")
    rule = getattr(side, "SESSION_RULE", False)
    if rule is not None and not isinstance(rule, str):
        raise Refusal(f"missing operation: SESSION_RULE in {where}; the harness plugin and the "
                      f"side it loads are out of step")
    return side


def load_plastic():
    folder = plastic_folder()
    script = None if folder is None else folder / f"{PLASTIC_MODULE}.py"
    if script is None or not script.is_file():
        raise Refusal(ABSENT + ("" if folder is None else f" (no {PLASTIC_MODULE}.py in {folder})"))
    if str(folder) not in sys.path:
        sys.path.insert(1, str(folder))
    spec = importlib.util.spec_from_file_location(PLASTIC_MODULE, script)
    module = importlib.util.module_from_spec(spec)
    try:
        spec.loader.exec_module(module)
    except Exception as error:
        raise Refusal(f"{ABSENT}: {script} did not load: {type(error).__name__}: "
                      f"{error}") from None
    return checked(module, f"harness-plastic's side {script.as_posix()}")


def side(system):
    if system == "none":
        return None
    if system not in LOADED:
        if system == "git":
            import vc_git
            LOADED[system] = checked(vc_git, "the kernel's git side")
        elif system == "plastic":
            LOADED[system] = load_plastic()
        else:
            raise Refusal(f"System {system}: not supported by these calls")
    return LOADED[system]
