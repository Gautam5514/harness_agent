"""python -m harness.db migrate"""

import sys

from .. import env
from . import migrate

if __name__ == "__main__":
    env.load()
    if sys.argv[1:] != ["migrate"]:
        sys.exit("usage: python -m harness.db migrate")
    applied = migrate()
    print("Applied: " + (", ".join(applied) if applied else "nothing (up to date)"))
