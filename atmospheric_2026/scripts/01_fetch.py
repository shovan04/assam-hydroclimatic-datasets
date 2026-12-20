"""Fetch 2026 atmospheric variables for Assam from Open-Meteo (ERA5).

Six hourly variables: pressure_msl, temperature_2m, wind_speed_10m,
relative_humidity_2m, dew_point_2m, precipitation.

Requests are split by quarter and by 20-district batches. Raw responses are
saved gzipped so the data can be rebuilt without network access.

    python scripts/01_fetch.py
    python scripts/01_fetch.py --force
"""

from __future__ import annotations

import argparse
import csv
import gzip
import json
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from config import (API_URL, BATCH_SIZE, DISTRICTS_CSV, END_DATE, QUARTERS,
                    RAW, RETRIES, RETRY_SLEEP, REQUEST_DELAY, START_DATE,
                    USER_AGENT, VARIABLES, ensure_dirs, open_url)


def get_json(url: str) -> dict | list:
    last = None
    for attempt in range(1, RETRIES + 1):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
            with open_url(req, timeout=300) as resp:
                return json.loads(resp.read().decode("utf-8"))
        except (urllib.error.URLError, TimeoutError, json.JSONDecodeError) as exc:
            last = exc
            wait = RETRY_SLEEP * (2 ** (attempt - 1))
            print(f"    retry {attempt}/{RETRIES} in {wait}s ({exc})", file=sys.stderr)
            time.sleep(wait)
    raise RuntimeError(f"Open-Meteo request failed: {url}") from last


def build_url(lats: list[float], lons: list[float], start: str, end: str) -> str:
    params = {
        "latitude": ",".join(f"{v:.5f}" for v in lats),
        "longitude": ",".join(f"{v:.5f}" for v in lons),
        "start_date": start,
        "end_date": end,
        "hourly": ",".join(VARIABLES.keys()),
        "timezone": "Asia/Kolkata",
    }
    return API_URL + "?" + urllib.parse.urlencode(params)


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--force", action="store_true")
    args = parser.parse_args()
    ensure_dirs()

    with DISTRICTS_CSV.open(encoding="utf-8") as fh:
        districts = list(csv.DictReader(fh))
    print(f"Districts: {len(districts)}; period {START_DATE} .. {END_DATE}")

    for qi, (start, end) in enumerate(QUARTERS, 1):
        if start > END_DATE:
            continue
        end = min(end, END_DATE)
        for offset in range(0, len(districts), BATCH_SIZE):
            batch = districts[offset:offset + BATCH_SIZE]
            label = f"q{qi}_{offset // BATCH_SIZE + 1}"
            dest = RAW / f"openmeteo_{label}.json.gz"
            if dest.exists() and not args.force:
                print(f"[{label}] cached")
                continue

            url = build_url([float(d["latitude"]) for d in batch],
                            [float(d["longitude"]) for d in batch], start, end)
            print(f"[{label}] {start}..{end}, {len(batch)} districts, "
                  f"{len(VARIABLES)} variables")
            payload = get_json(url)
            with gzip.open(dest, "wt", encoding="utf-8") as fh:
                json.dump({
                    "url": url,
                    "districts": [d["district"] for d in batch],
                    "start": start,
                    "end": end,
                    "payload": payload,
                }, fh)
            time.sleep(REQUEST_DELAY)

    print(f"Done. Raw files -> {RAW}")


if __name__ == "__main__":
    main()
