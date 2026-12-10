"""python -m harness.db migrate | backup [folder] | restore <file> --yes"""

import sys

from .. import env
from . import migrate

USAGE = ("usage: python -m harness.db migrate\n"
         "       python -m harness.db backup [folder]\n"
         "       python -m harness.db restore <file> --yes   (into an empty, migrated branch)")

if __name__ == "__main__":
    env.load()
    args = sys.argv[1:]
    if args == ["migrate"]:
        applied = migrate()
        print("Applied: " + (", ".join(applied) if applied else "nothing (up to date)"))
    elif args[:1] == ["backup"] and len(args) <= 2:
        from .backup import backup
        path, manifest = backup(*args[1:])
        print(f"Saved {path}  ({', '.join(f'{t} {n}' for t, n in manifest['tables'].items())})")
    elif args[:1] == ["restore"] and len(args) == 3 and args[2] == "--yes":
        from .backup import restore
        manifest = restore(args[1])
        print(f"Restored backup from {manifest['created_at']} ({manifest['branch']}).")
    else:
        sys.exit(USAGE)
