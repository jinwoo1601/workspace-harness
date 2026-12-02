import sys
from pathlib import Path

import plastic
import trees
from plastic import Refusal


def sweep(start):
    main = plastic.main_checkout(start)
    facts = plastic.read_facts(main / "CLAUDE.md")
    main_branch = facts.need(plastic.MAIN)
    folder = plastic.trees_folder(main, facts)
    removed = kept = 0
    for file in sorted(folder.glob("*" + plastic.RECORD_SUFFIX)):
        shown = file.name[:-len(plastic.RECORD_SUFFIX)]
        try:
            record = plastic.load_record(file)
            shown = record.path
            trees.remove(record, main_branch)
        except Refusal as refusal:
            print(f"kept {shown}: {refusal}", flush=True)
            kept += 1
        else:
            print(f"removed {record.path}", flush=True)
            removed += 1
    print(f"removed {removed}, kept {kept}")


def main():
    try:
        sweep(Path.cwd())
    except Refusal as refusal:
        print(f"sweep: refused: {refusal}")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
