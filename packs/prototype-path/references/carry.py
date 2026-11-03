# =============================================================================
# Purpose:  The prototype path's carry: a topic's design directory copied into the scratch area and back across a branch switch
# Layer:    Scripts
# Owns:     (script, no public types)
# Depends:  (none)
# =============================================================================

import argparse
import shutil
import sys
from pathlib import Path


def main(argv):
    parser = argparse.ArgumentParser(prog="carry.py")
    parser.add_argument("verb", choices=["save", "restore"])
    parser.add_argument("folder")
    args = parser.parse_args(argv[1:])
    root = Path.cwd().resolve()
    folder = (root / args.folder).resolve()
    if root not in folder.parents:
        print(f"refused: {args.folder} is not under the root")
        return 1
    relative = Path(".scratch", "carry", folder.name)
    stash = root / relative
    shown = relative.as_posix()
    if args.verb == "save":
        if not folder.is_dir():
            print(f"refused: {args.folder} is not a directory")
            return 1
        if stash.exists():
            print(f"refused: {shown} already exists")
            return 1
        source, target = folder, stash
        done = f"saved: {args.folder} to {shown}"
    else:
        if not stash.is_dir():
            print(f"refused: {shown} is not a directory")
            return 1
        if folder.exists():
            print(f"refused: {args.folder} already exists")
            return 1
        source, target = stash, folder
        done = f"restored: {shown} to {args.folder}"
    try:
        shutil.copytree(source, target)
    except OSError as error:
        print(f"failed: {error}")
        return 3
    print(done)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
