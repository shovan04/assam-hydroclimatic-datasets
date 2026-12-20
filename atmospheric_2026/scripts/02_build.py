"""Resample the fetched hourly data to 3-hourly (8 slots/day) and write CSVs.

Outputs (processed/):
    assam_atmospheric_3hourly_2026.csv    long format, one row per district/slot
    assam_atmospheric_daily_wide_2026.csv wide format, 8 columns per parameter
    dataset_manifest.json                coverage, units, provenance

Precipitation is summed over each 3-hour window. The other five variables are
instantaneous values taken at the start of the window (00, 03, 06, ... 21 IST).
"""

from __future__ import annotations

import csv
import gzip
import json
from collections import defaultdict
from pathlib import Path

from config import (END_DATE, INTERVAL_HOURS, PROCESSED, RAW, SLOTS_PER_DAY,
                    START_DATE, VARIABLES, YEAR, ensure_dirs)


def as_list(payload: dict | list) -> list[dict]:
    return payload if isinstance(payload, list) else [payload]


def clean(value) -> float | None:
    if value is None:
        return None
    try:
        return round(float(value), 4)
    except (TypeError, ValueError):
        return None


def fmt(value) -> str:
    return "" if value is None else str(value)


def main() -> None:
    ensure_dirs()
    buckets: dict[tuple[str, str, int], dict] = {}

    for path in sorted(RAW.glob("openmeteo_*.json.gz")):
        with gzip.open(path, "rt", encoding="utf-8") as fh:
            meta = json.load(fh)
        districts = meta["districts"]
        responses = as_list(meta["payload"])
        if len(responses) != len(districts):
            print(f"WARNING {path.name}: {len(responses)} responses for "
                  f"{len(districts)} districts", file="stderr")
        for idx, resp in enumerate(responses):
            if idx >= len(districts):
                break
            district = districts[idx]
            block = resp.get("hourly", {})
            times = block.get("time", [])
            series = {key: block.get(key, []) for key in VARIABLES}

            for i, timestamp in enumerate(times):
                date_part, hour_part = timestamp[:10], int(timestamp[11:13])
                slot = hour_part // INTERVAL_HOURS
                key = (district, date_part, slot)
                bucket = buckets.get(key)
                if bucket is None:
                    bucket = {
                        "datetime": f"{date_part}T{slot * INTERVAL_HOURS:02d}:00",
                        "instant": {},
                        "precip": 0.0,
                    }
                    buckets[key] = bucket

                # Rainfall accumulates over the 3-hour window.
                rain = clean(series["precipitation"][i]) if i < len(series["precipitation"]) else None
                if rain is not None:
                    bucket["precip"] += rain

                # Instantaneous variables at the first hour of each window.
                if hour_part % INTERVAL_HOURS == 0:
                    for var in VARIABLES:
                        if var == "precipitation":
                            continue
                        values = series[var]
                        bucket["instant"][var] = clean(values[i]) if i < len(values) else None

    # Missing instantaneous readings are left blank rather than fabricated.
    ordered = sorted(buckets.items(), key=lambda item: (item[0][0], item[0][1], item[0][2]))

    friendly = {var: names[0] for var, names in VARIABLES.items()}
    long_cols = ["district", "date", "slot", "datetime_ist"] + list(friendly.values())
    long_path = PROCESSED / f"assam_atmospheric_3hourly_{YEAR}.csv"
    with long_path.open("w", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh)
        w.writerow(long_cols)
        for (district, date_part, slot), bucket in ordered:
            w.writerow([
                district, date_part, slot, bucket["datetime"],
                *[fmt(bucket["instant"].get(var)) if var != "precipitation"
                  else fmt(round(bucket["precip"], 4)) for var in VARIABLES],
            ])

    # Wide daily table: 8 slots per parameter, plus 24-hour rainfall total.
    wide_cols = ["district", "date"]
    for var in VARIABLES:
        for slot in range(SLOTS_PER_DAY):
            wide_cols.append(f"{friendly[var]}_{slot * INTERVAL_HOURS:02d}")
    wide_cols.append("precipitation_24h_mm")

    daily: dict[tuple[str, str], dict] = defaultdict(dict)
    for (district, date_part, slot), bucket in ordered:
        daily[(district, date_part)][slot] = bucket

    wide_path = PROCESSED / f"assam_atmospheric_daily_wide_{YEAR}.csv"
    with wide_path.open("w", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh)
        w.writerow(wide_cols)
        for (district, date_part), slots in sorted(daily.items()):
            row = [district, date_part]
            total_rain = 0.0
            for var in VARIABLES:
                for slot in range(SLOTS_PER_DAY):
                    bucket = slots.get(slot)
                    if bucket is None:
                        row.append("")
                    elif var == "precipitation":
                        value = round(bucket["precip"], 4)
                        total_rain += bucket["precip"]
                        row.append(str(value))
                    else:
                        row.append(fmt(bucket["instant"].get(var)))
            row.append(str(round(total_rain, 4)))
            w.writerow(row)

    manifest = {
        "dataset": f"Assam atmospheric data {YEAR}, 3-hourly",
        "region": "Assam, India - 35 districts (same centroids as the cloudburst dataset)",
        "coverage": {"from": START_DATE, "to": END_DATE},
        "interval_hours": INTERVAL_HOURS,
        "slots_per_day": SLOTS_PER_DAY,
        "slot_start_hours_ist": [s * INTERVAL_HOURS for s in range(SLOTS_PER_DAY)],
        "variables": {names[0]: {"api_variable": var, "unit": names[1]}
                      for var, names in VARIABLES.items()},
        "rows_3hourly": len(ordered),
        "rows_daily_wide": len(daily),
        "aggregation": {
            "precipitation": "sum of 3 hourly values in the window (mm/3h)",
            "other_variables": "instantaneous value at window start (00,03,...,21 IST)",
        },
        "source": "Open-Meteo Historical Weather API (ERA5), https://archive-api.open-meteo.com/v1/archive",
        "caveat": f"{YEAR} ERA5 archive data may be provisional and the year is "
                  "incomplete; final values can be revised by the provider.",
        "license": "CC BY-NC 4.0 (see ../../LICENSE); upstream ERA5/Open-Meteo "
                   "terms apply to the source data (see ../../NOTICE).",
    }
    with (PROCESSED / "dataset_manifest.json").open("w", encoding="utf-8") as fh:
        json.dump(manifest, fh, indent=2)

    print(f"3-hourly rows: {len(ordered):,}")
    print(f"Daily wide rows: {len(daily):,}")
    print("Done.")


if __name__ == "__main__":
    main()
