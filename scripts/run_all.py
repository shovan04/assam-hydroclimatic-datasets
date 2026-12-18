"""Run the complete Assam cloudburst dataset pipeline in order.

    python scripts/run_all.py
    python scripts/run_all.py --force      # re-download all cached files

Steps:
    1. 01_boundaries.py   Assam district boundary + centroids
    2. 02_openmeteo.py    hourly + daily rainfall (ERA5 via Open-Meteo API)
    3. 03_nasa_power.py   independent daily rainfall cross-check (NASA POWER API)
    4. 04_auxiliary.py    landslides (GSI/GLC), FRIMS breaches, NASA EONET
    5. 05_build_dataset.py merge, detect cloudbursts, build ML table
"""

from __future__ import annotations

import argparse
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent

STEPS = [
    "01_boundaries.py",
    "02_openmeteo.py",
    "03_nasa_power.py",
    "04_auxiliary.py",
    "05_build_dataset.py",
]


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--force", action="store_true",
                        help="Re-download data instead of using cached files")
    args = parser.parse_args()

    for step in STEPS:
        cmd = [sys.executable, str(HERE / step)]
        if args.force and step != "05_build_dataset.py":
            cmd.append("--force")
        print("\n" + "=" * 70)
        print("RUNNING", " ".join(cmd))
        print("=" * 70)
        subprocess.run(cmd, check=True)

    print("\nPipeline complete. Final datasets are in processed/")


if __name__ == "__main__":
    main()
