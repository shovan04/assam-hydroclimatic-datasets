"""Independent daily-rainfall cross-check from the NASA POWER API.

NASA POWER (MERRA-2 based) is coarser than ERA5/Open-Meteo, but it is a
completely independent API and is useful for sanity-checking extreme days.

No API key needed. One request per district for 2018-2025.
Docs: https://power.larc.nasa.gov/docs/services/temporal/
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
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from config import (END_YEAR, NASA_POWER_URL, PROCESSED, RAW, RETRIES,
                    RETRY_SLEEP, REQUEST_DELAY, START_YEAR, USER_AGENT,
                    ensure_dirs, open_url)


def get_json(url: str) -> dict:
    last = None
    for attempt in range(1, RETRIES + 1):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
            with open_url(req, timeout=180) as resp:
                return json.loads(resp.read().decode("utf-8"))
        except (urllib.error.URLError, TimeoutError, json.JSONDecodeError) as exc:
            last = exc
            wait = RETRY_SLEEP * (2 ** (attempt - 1))
            print(f"    retry {attempt}/{RETRIES} in {wait}s ({exc})", file=sys.stderr)
            time.sleep(wait)
    raise RuntimeError(f"NASA POWER request failed: {url}") from last


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--force", action="store_true")
    args = parser.parse_args()
    ensure_dirs()

    with (PROCESSED / "assam_districts.csv").open(encoding="utf-8") as fh:
        districts = list(csv.DictReader(fh))

    raw_dir = RAW / "rainfall" / "nasa_power"
    raw_dir.mkdir(parents=True, exist_ok=True)
    out_dir = RAW / "rainfall" / "daily_power"
    out_dir.mkdir(parents=True, exist_ok=True)

    for i, district in enumerate(districts, 1):
        name = district["district"]
        safe = name.replace(" ", "_").replace("(", "").replace(")", "")
        out_csv = out_dir / f"power_daily_{safe}.csv"
        if out_csv.exists() and not args.force:
            continue
        params = {
            "parameters": "PRECTOTCORR",
            "community": "AG",
            "longitude": district["longitude"],
            "latitude": district["latitude"],
            "start": f"{START_YEAR}0101",
            "end": f"{END_YEAR}1231",
            "format": "JSON",
        }
        url = NASA_POWER_URL + "?" + urllib.parse.urlencode(params)
        print(f"[{i}/{len(districts)}] NASA POWER: {name}")
        payload = get_json(url)

        with gzip.open(raw_dir / f"power_{safe}.json.gz", "wt", encoding="utf-8") as fh:
            json.dump({"url": url, "payload": payload}, fh)

        values = (payload.get("properties", {})
                        .get("parameter", {})
                        .get("PRECTOTCORR", {}))
        with out_csv.open("w", newline="", encoding="utf-8") as fh:
            w = csv.writer(fh)
            w.writerow(["district", "date", "precipitation_mm"])
            for key in sorted(values):
                day = datetime.strptime(key, "%Y%m%d").date().isoformat()
                w.writerow([name, day, values[key]])
    print("Done. NASA POWER daily CSVs -> raw/rainfall/daily_power/")


if __name__ == "__main__":
    main()
