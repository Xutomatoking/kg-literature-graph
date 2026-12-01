#!/usr/bin/env python3
"""Entry point used by the submission bundle.

The evaluation harness installs the skill and runs it on a case; this script is
the thin wrapper the bundle's manifest names. It forwards to the real CLI:

    python3 src/reproduce.py                 # /input -> /app/output
    python3 src/reproduce.py --input X --out Y
"""

import os
import subprocess
import sys

SKILL_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
KG = os.path.join(SKILL_ROOT, "scripts", "kg.py")


def main(argv):
    args = argv[1:]
    if not any(a in ("--input",) for a in args):
        args = ["run", "--input", "/input", "--out", "/app/output"] + args
    return subprocess.call([sys.executable, KG] + args)


if __name__ == "__main__":
    sys.exit(main(sys.argv))
