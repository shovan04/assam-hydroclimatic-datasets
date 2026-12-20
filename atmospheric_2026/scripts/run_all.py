"""Run the 2026 atmospheric dataset pipeline.

    python scripts/run_all.py
    python scripts/run_all.py --force
"""

from __future__ import annotations

import argparse
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
STEPS = ["01_fetch.py", "02_build.py"]


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--force", action="store_true")
    args = parser.parse_args()
    for step in STEPS:
        cmd = [sys.executable, str(HERE / step)]
        if args.force and step == "01_fetch.py":
            cmd.append("--force")
        print("\n" + "=" * 66)
        print("RUNNING", " ".join(cmd))
        print("=" * 66)
        subprocess.run(cmd, check=True)
    print("\nDone. Datasets are in processed/")


if __name__ == "__main__":
    main()
