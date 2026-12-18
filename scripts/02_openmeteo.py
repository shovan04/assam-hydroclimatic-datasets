"""Fetch Assam rainfall from the Open-Meteo Historical Weather API (ERA5).

No API key needed. Two products are downloaded for 2018-2025:

  1. Hourly precipitation, 1 May - 31 Oct each year  -> cloudburst detection
  2. Daily precipitation, 1 Jan - 31 Dec each year    -> antecedent moisture

API: https://open-meteo.com/en/docs/historical-weather-api
Raw responses are kept (gzipped) for provenance, then parsed into tidy CSVs.

Usage:
    python scripts/02_openmeteo.py            # skip years already downloaded
    python scripts/02_openmeteo.py --force    # re-download everything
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

from config import (BATCH_SIZE, DOCS, HOURLY_MONTH_END, HOURLY_MONTH_START,
                    OPEN_METEO_URL, PROCESSED, RAW, RETRIES, RETRY_SLEEP,
                    REQUEST_DELAY, USER_AGENT, all_years, ensure_dirs,
                    hourly_bounds, open_url, year_bounds)


def get_json(url: str) -> dict | list:
    last_error = None
    for attempt in range(1, RETRIES + 1):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
            with open_url(req, timeout=300) as resp:
                payload = json.loads(resp.read().decode("utf-8"))
            time.sleep(REQUEST_DELAY)
            return payload
        except (urllib.error.URLError, TimeoutError, json.JSONDecodeError) as exc:
            last_error = exc
            wait = RETRY_SLEEP * (2 ** (attempt - 1))
            print(f"    attempt {attempt}/{RETRIES} failed ({exc}); retry in {wait}s",
                  file=sys.stderr)
            time.sleep(wait)
    raise RuntimeError(f"Failed after {RETRIES} attempts: {url}") from last_error


def build_url(lats: list[float], lons: list[float], start: str, end: str,
              hourly: bool) -> str:
    params = {
        "latitude": ",".join(f"{v:.5f}" for v in lats),
        "longitude": ",".join(f"{v:.5f}" for v in lons),
        "start_date": start,
        "end_date": end,
        "timezone": "Asia/Kolkata",
    }
    if hourly:
        params["hourly"] = "precipitation"
    else:
        params["daily"] = "precipitation_sum"
    return OPEN_METEO_URL + "?" + urllib.parse.urlencode(params)


def as_list(payload: dict | list) -> list[dict]:
    return payload if isinstance(payload, list) else [payload]


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--force", action="store_true")
    args = parser.parse_args()
    ensure_dirs()

    with (PROCESSED / "assam_districts.csv").open(encoding="utf-8") as fh:
        districts = list(csv.DictReader(fh))
    print(f"Districts: {len(districts)}")

    raw_dir = RAW / "rainfall" / "openmeteo"
    out_hourly = RAW / "rainfall" / "hourly"
    out_daily = RAW / "rainfall" / "daily"
    for d in (raw_dir, out_hourly, out_daily):
        d.mkdir(parents=True, exist_ok=True)

    manifest = []

    for year in all_years():
        hourly_csv = out_hourly / f"hourly_assam_{year}.csv.gz"
        daily_csv = out_daily / f"daily_assam_{year}.csv"
        if hourly_csv.exists() and daily_csv.exists() and not args.force:
            print(f"[{year}] already downloaded, skipping")
            continue

        h_start, h_end = hourly_bounds(year)
        d_start, d_end = year_bounds(year)
        hourly_rows: list[list] = []
        daily_rows: list[list] = []

        for offset in range(0, len(districts), BATCH_SIZE):
            batch = districts[offset:offset + BATCH_SIZE]
            lats = [float(x["latitude"]) for x in batch]
            lons = [float(x["longitude"]) for x in batch]

            for hourly, start, end, sink in (
                (True, h_start, h_end, hourly_rows),
                (False, d_start, d_end, daily_rows),
            ):
                url = build_url(lats, lons, start, end, hourly)
                label = "hourly" if hourly else "daily"
                print(f"[{year}] {label} batch {offset // BATCH_SIZE + 1}: "
                      f"{len(batch)} districts, {start}..{end}")
                payload = get_json(url)

                raw_path = raw_dir / f"{label}_{year}_{offset // BATCH_SIZE + 1}.json.gz"
                with gzip.open(raw_path, "wt", encoding="utf-8") as fh:
                    json.dump({"url": url, "payload": payload}, fh)

                responses = as_list(payload)
                if len(responses) != len(batch):
                    print(f"  WARNING: got {len(responses)} responses for "
                          f"{len(batch)} districts", file=sys.stderr)
                for idx, resp in enumerate(responses):
                    if idx >= len(batch):
                        break
                    district = batch[idx]["district"]
                    if hourly:
                        block = resp.get("hourly", {})
                        times = block.get("time", [])
                        values = block.get("precipitation", [])
                        sink.extend([district, t, v] for t, v in zip(times, values))
                    else:
                        block = resp.get("daily", {})
                        times = block.get("time", [])
                        values = block.get("precipitation_sum", [])
                        sink.extend([district, t, v] for t, v in zip(times, values))

        with gzip.open(hourly_csv, "wt", newline="", encoding="utf-8") as fh:
            w = csv.writer(fh)
            w.writerow(["district", "timestamp_ist", "precipitation_mm"])
            w.writerows(hourly_rows)
        with daily_csv.open("w", newline="", encoding="utf-8") as fh:
            w = csv.writer(fh)
            w.writerow(["district", "date", "precipitation_sum_mm"])
            w.writerows(daily_rows)

        manifest.append({
            "year": year,
            "hourly_rows": len(hourly_rows),
            "daily_rows": len(daily_rows),
            "hourly_period": f"{h_start}..{h_end}",
            "daily_period": f"{d_start}..{d_end}",
            "source": "Open-Meteo Historical Weather API (ERA5 reanalysis)",
        })
        print(f"[{year}] wrote {len(hourly_rows):,} hourly and "
              f"{len(daily_rows):,} daily rows")

    with (DOCS / "rainfall_manifest.json").open("w", encoding="utf-8") as fh:
        json.dump(manifest, fh, indent=2)
    print("Done. Manifest -> docs/rainfall_manifest.json")


if __name__ == "__main__":
    main()
