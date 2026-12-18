"""Merge all downloaded sources into analysis-ready Assam cloudburst datasets.

Outputs (processed/):
    assam_hourly_precipitation_2018_2025.csv.gz   all hourly May-Oct observations
    assam_daily_rainfall_2018_2025.csv            full-year district-day panel
    assam_cloudburst_events_2018_2025.csv         detected event rows
    assam_training_dataset_2018_2025.csv          ML-ready district-day table
    dataset_manifest.json                        provenance + coverage summary

Cloudburst definition (IMD): >= 100 mm in one hour. Lower thresholds are kept
as explicit proxy labels because reanalysis smooths sub-hourly extremes.
"""

from __future__ import annotations

import csv
import gzip
import json
import sys
from collections import defaultdict, deque
from datetime import date, datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from config import (CLOUDBURST_MM_PER_HOUR, DOCS, END_YEAR,
                    EXTREME_DAILY_MM, HEAVY_RAIN_MM_PER_HOUR, PROCESSED,
                    PROCESSED as OUT, PROXY_3H_MM, PROXY_DAILY_150_MM,
                    PROXY_DAILY_200_MM, PROXY_P995, PROXY_P999, RAW,
                    START_YEAR, THREE_HOUR_MM, all_years, ensure_dirs)

HOURLY_DIR = RAW / "rainfall" / "hourly"
DAILY_DIR = RAW / "rainfall" / "daily"
POWER_DIR = RAW / "rainfall" / "daily_power"


def fnum(value) -> float:
    try:
        return float(value)
    except (TypeError, ValueError):
        return 0.0


def hm_key(timestamp: str) -> str:
    """'2022-06-01T00:00' -> '2022-06-01'."""
    return timestamp[:10]


def nearest_percentile(values: list[float], p: float) -> float:
    """Nearest-rank percentile; values must be sorted."""
    if not values:
        return 0.0
    index = min(len(values) - 1, max(0, int(round(p * (len(values) - 1)))))
    return values[index]


def parse_loose_date(raw: str):
    raw = (raw or "").strip()
    if not raw or raw.lower() in {"na", "nan", "none", "n/a"}:
        return None
    for fmt in ("%Y-%m-%d", "%d-%m-%Y", "%d/%m/%Y", "%d %B %Y",
                "%d %b %Y", "%B %Y", "%Y"):
        try:
            return datetime.strptime(raw[:30], fmt).date()
        except ValueError:
            continue
    # Pull a year out of free text like "2nd to 8th August 2023".
    for token in raw.replace(",", " ").split():
        if len(token) == 4 and token.isdigit() and 1900 < int(token) < 2100:
            return datetime(int(token), 1, 1).date()
    return None


def build_hourly_aggregates():
    """Stream hourly files -> (district,date) aggregates + combined gz CSV."""
    agg: dict[tuple[str, str], dict] = {}
    combined = OUT / f"assam_hourly_precipitation_{START_YEAR}_{END_YEAR}.csv.gz"
    district_counts: dict[str, int] = defaultdict(int)
    n_rows = 0

    with gzip.open(combined, "wt", newline="", encoding="utf-8") as combined_fh:
        w = csv.writer(combined_fh)
        w.writerow(["district", "timestamp_ist", "precipitation_mm"])
        for year in all_years():
            path = HOURLY_DIR / f"hourly_assam_{year}.csv.gz"
            if not path.exists():
                print(f"  MISSING {path}", file=sys.stderr)
                continue
            current_district = None
            last3: deque[float] = deque(maxlen=3)
            with gzip.open(path, "rt", encoding="utf-8") as fh:
                for row in csv.DictReader(fh):
                    district = row["district"]
                    value = fnum(row["precipitation_mm"])
                    timestamp = row["timestamp_ist"]
                    w.writerow([district, timestamp, value])
                    n_rows += 1
                    district_counts[district] += 1
                    if district != current_district:
                        current_district = district
                        last3.clear()

                    last3.append(value)
                    day = hm_key(timestamp)
                    key = (district, day)
                    rec = agg.get(key)
                    if rec is None:
                        rec = {
                            "hours": 0, "sum_hourly_mm": 0.0, "max_hourly_mm": 0.0,
                            "hours_ge_50": 0, "hours_ge_100": 0, "max_3h_mm": 0.0,
                        }
                        agg[key] = rec
                    rec["hours"] += 1
                    rec["sum_hourly_mm"] += value
                    rec["max_hourly_mm"] = max(rec["max_hourly_mm"], value)
                    if value >= HEAVY_RAIN_MM_PER_HOUR:
                        rec["hours_ge_50"] += 1
                    if value >= CLOUDBURST_MM_PER_HOUR:
                        rec["hours_ge_100"] += 1
                    if len(last3) == 3:
                        rec["max_3h_mm"] = max(rec["max_3h_mm"], sum(last3))
    return agg, n_rows, district_counts


def build_daily_panel():
    """Full-year daily rainfall with rolling features, per district."""
    by_district: dict[str, list[tuple[str, float]]] = defaultdict(list)
    seen: set[tuple[str, str]] = set()
    for year in all_years():
        path = DAILY_DIR / f"daily_assam_{year}.csv"
        if not path.exists():
            print(f"  MISSING {path}", file=sys.stderr)
            continue
        with path.open(encoding="utf-8") as fh:
            for row in csv.DictReader(fh):
                key = (row["district"], row["date"])
                if key in seen:
                    continue
                seen.add(key)
                by_district[row["district"]].append((row["date"], fnum(row["precipitation_sum_mm"])))

    panel: dict[tuple[str, str], dict] = {}
    for district, values in by_district.items():
        values.sort(key=lambda x: x[0])
        days = [d for d, _ in values]
        vals = [v for _, v in values]
        prefix = [0.0]
        for v in vals:
            prefix.append(prefix[-1] + v)
        for i, day in enumerate(days):
            panel[(district, day)] = {
                "daily_sum_mm": vals[i],
                "lag1d_sum_mm": vals[i - 1] if i > 0 else "",
                "rolling_3d_sum_mm": prefix[i + 1] - prefix[max(0, i - 2)],
                "rolling_7d_sum_mm": prefix[i + 1] - prefix[max(0, i - 6)],
                "rolling_30d_sum_mm": prefix[i + 1] - prefix[max(0, i - 29)],
            }

    # Full-year panel CSV
    full_csv = OUT / f"assam_daily_rainfall_{START_YEAR}_{END_YEAR}.csv"
    fields = ["district", "date", "daily_sum_mm", "lag1d_sum_mm",
              "rolling_3d_sum_mm", "rolling_7d_sum_mm", "rolling_30d_sum_mm"]
    with full_csv.open("w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=fields)
        w.writeheader()
        for (district, day), rec in sorted(panel.items()):
            w.writerow({"district": district, "date": day, **rec})
    return panel


def build_landslide_features():
    """District-level static counts and loose 7-day temporal counts."""
    path = PROCESSED / "assam_landslides.csv"
    static: dict[str, int] = defaultdict(int)
    events: dict[tuple[str, object], int] = defaultdict(int)
    if path.exists():
        with path.open(encoding="utf-8") as fh:
            for row in csv.DictReader(fh):
                district = (row.get("district") or "").strip().title()
                if not district:
                    continue
                static[district] += 1
                day = parse_loose_date(row.get("event_date_raw", ""))
                if day is not None:
                    events[(district, day)] += 1
    return static, events


def main() -> None:
    ensure_dirs()
    print("Aggregating hourly rainfall...")
    hourly, n_hourly_rows, hourly_counts = build_hourly_aggregates()
    print(f"  {n_hourly_rows:,} hourly rows -> {len(hourly):,} district-days")

    print("Calibrating district-specific proxy thresholds...")
    hourly_by_district: dict[str, list[float]] = defaultdict(list)
    for (district, _), rec in hourly.items():
        hourly_by_district[district].append(rec["max_hourly_mm"])
    for values in hourly_by_district.values():
        values.sort()
    thresholds995 = {d: nearest_percentile(v, PROXY_P995)
                     for d, v in hourly_by_district.items()}
    thresholds999 = {d: nearest_percentile(v, PROXY_P999)
                     for d, v in hourly_by_district.items()}
    print(f"  mean p99.5 = {sum(thresholds995.values())/len(thresholds995):.1f} mm/h; "
          f"mean p99.9 = {sum(thresholds999.values())/len(thresholds999):.1f} mm/h")

    print("Building daily panel...")
    daily = build_daily_panel()
    print(f"  {len(daily):,} district-days")

    print("Loading landslide/index features...")
    ls_static, ls_events = build_landslide_features()

    training_fields = [
        "district", "date", "year", "month", "daily_sum_mm",
        "max_hourly_mm", "max_3h_mm", "hours_ge_50mm", "hours_ge_100mm",
        "hourly_sum_may_oct_mm", "hours_with_data",
        "lag1d_sum_mm", "rolling_3d_sum_mm", "rolling_7d_sum_mm",
        "rolling_30d_sum_mm", "gsi_glc_landslide_records_district",
        "landslide_events_7d_proxy",
        "district_p995_hourly_mm", "district_p999_hourly_mm",
        "label_cloudburst_100mmph", "label_heavy_50mmph",
        "label_3hour_150mm", "label_extreme_daily_250mm",
        "label_proxy_extreme_p995", "label_proxy_extreme_p999",
        "label_proxy_3h_100mm", "label_proxy_daily_150mm",
        "label_proxy_daily_200mm",
    ]

    training_csv = OUT / f"assam_training_dataset_{START_YEAR}_{END_YEAR}.csv"
    events_csv = OUT / f"assam_cloudburst_events_{START_YEAR}_{END_YEAR}.csv"
    event_fields = ["district", "date", "max_hourly_mm", "max_3h_mm",
                    "daily_sum_mm", "hours_ge_50mm", "hours_ge_100mm",
                    "event_type", "severity_score"]

    n_train = n_events = n_cloudburst = 0
    with training_csv.open("w", newline="", encoding="utf-8") as tf, \
         events_csv.open("w", newline="", encoding="utf-8") as ef:
        tw = csv.DictWriter(tf, fieldnames=training_fields)
        ew = csv.DictWriter(ef, fieldnames=event_fields)
        tw.writeheader()
        ew.writeheader()

        for (district, day), h in sorted(hourly.items()):
            d = daily.get((district, day), {})
            year, month, _ = day.split("-")
            daily_mm = fnum(d.get("daily_sum_mm"))
            cb = h["max_hourly_mm"] >= CLOUDBURST_MM_PER_HOUR
            heavy = h["max_hourly_mm"] >= HEAVY_RAIN_MM_PER_HOUR
            three = h["max_3h_mm"] >= THREE_HOUR_MM
            extreme = daily_mm >= EXTREME_DAILY_MM
            p995 = h["max_hourly_mm"] >= thresholds995[district]
            p999 = h["max_hourly_mm"] >= thresholds999[district]
            proxy3 = h["max_3h_mm"] >= PROXY_3H_MM
            daily150 = daily_mm >= PROXY_DAILY_150_MM
            daily200 = daily_mm >= PROXY_DAILY_200_MM

            # Loose 7-day landslide proxy from the few parseable dates.
            ls7 = 0
            try:
                dt = datetime.strptime(day, "%Y-%m-%d").date()
                for offset in range(7):
                    ls7 += ls_events.get((district, date.fromordinal(dt.toordinal() - offset)), 0)
            except ValueError:
                pass

            row = {
                "district": district,
                "date": day,
                "year": year,
                "month": month,
                "daily_sum_mm": round(fnum(d.get("daily_sum_mm")), 3),
                "max_hourly_mm": round(h["max_hourly_mm"], 3),
                "max_3h_mm": round(h["max_3h_mm"], 3),
                "hours_ge_50mm": h["hours_ge_50"],
                "hours_ge_100mm": h["hours_ge_100"],
                "hourly_sum_may_oct_mm": round(h["sum_hourly_mm"], 3),
                "hours_with_data": h["hours"],
                "lag1d_sum_mm": d.get("lag1d_sum_mm", ""),
                "rolling_3d_sum_mm": round(fnum(d.get("rolling_3d_sum_mm")), 3),
                "rolling_7d_sum_mm": round(fnum(d.get("rolling_7d_sum_mm")), 3),
                "rolling_30d_sum_mm": round(fnum(d.get("rolling_30d_sum_mm")), 3),
                "gsi_glc_landslide_records_district": ls_static.get(district, 0),
                "landslide_events_7d_proxy": ls7,
                "district_p995_hourly_mm": round(thresholds995[district], 3),
                "district_p999_hourly_mm": round(thresholds999[district], 3),
                "label_cloudburst_100mmph": int(cb),
                "label_heavy_50mmph": int(heavy),
                "label_3hour_150mm": int(three),
                "label_extreme_daily_250mm": int(extreme),
                "label_proxy_extreme_p995": int(p995),
                "label_proxy_extreme_p999": int(p999),
                "label_proxy_3h_100mm": int(proxy3),
                "label_proxy_daily_150mm": int(daily150),
                "label_proxy_daily_200mm": int(daily200),
            }
            tw.writerow(row)
            n_train += 1

            if cb or heavy or three or extreme or p995 or proxy3 or daily150:
                n_events += 1
                if cb:
                    n_cloudburst += 1
                if cb:
                    etype = "CLOUDBURST_100mm_per_hour"
                elif p999:
                    etype = "PROXY_P999_HOURLY"
                elif three:
                    etype = "THREE_HOUR_HEAVY_150mm"
                elif heavy:
                    etype = "HEAVY_50mm_per_hour"
                elif extreme:
                    etype = "EXTREME_DAILY_250mm"
                elif proxy3:
                    etype = "PROXY_3H_100mm"
                elif daily150:
                    etype = "PROXY_DAILY_150mm"
                else:
                    etype = "PROXY_DISTRICT_P995_HOURLY"
                ew.writerow({
                    "district": district,
                    "date": day,
                    "max_hourly_mm": row["max_hourly_mm"],
                    "max_3h_mm": row["max_3h_mm"],
                    "daily_sum_mm": row["daily_sum_mm"],
                    "hours_ge_50mm": h["hours_ge_50"],
                    "hours_ge_100mm": h["hours_ge_100"],
                    "event_type": etype,
                    "severity_score": round(
                        row["max_hourly_mm"] / CLOUDBURST_MM_PER_HOUR +
                        row["max_3h_mm"] / THREE_HOUR_MM +
                        row["daily_sum_mm"] / EXTREME_DAILY_MM, 3),
                })

    manifest = {
        "project": "Assam cloudburst event detection",
        "region": "Assam, India (all districts; bbox 88.0,23.5 - 97.0,28.5)",
        "years": f"{START_YEAR}-{END_YEAR}",
        "hourly_period_each_year": "01 May - 31 Oct (IST)",
        "districts": len(hourly_counts),
        "hourly_rows": n_hourly_rows,
        "district_day_rows_training": n_train,
        "detected_event_rows": n_events,
        "cloudburst_days_100mmph": n_cloudburst,
        "thresholds_mm": {
            "cloudburst_1h": CLOUDBURST_MM_PER_HOUR,
            "heavy_1h": HEAVY_RAIN_MM_PER_HOUR,
            "heavy_3h": THREE_HOUR_MM,
            "extreme_24h": EXTREME_DAILY_MM,
            "proxy_3h": PROXY_3H_MM,
            "proxy_daily_150": PROXY_DAILY_150_MM,
            "proxy_daily_200": PROXY_DAILY_200_MM,
            "proxy_percentiles": {"p99.5": PROXY_P995, "p99.9": PROXY_P999},
        },
        "important_caveat": (
            "ERA5 (~25 km) never reaches 100 mm/h over Assam in 2018-2025, so "
            "label_cloudburst_100mmph has zero positives. Use the explicit proxy "
            "labels (p99.5 / p99.9 / 3h>=100 / daily>=150) for modelling, or add "
            "IMD/GPM station or radar data for the strict IMD definition."
        ),
        "sources": [
            "Open-Meteo Historical Weather API (ERA5) - hourly + daily rainfall",
            "NASA POWER daily precipitation (independent cross-check, raw/)",
            "CivicDataLab IDS-DRR-Assam / IDEA-FRM - boundary, FRIMS events",
            "GSI field-validated landslide inventory (via SIH NER repo)",
            "NASA Global Landslide Catalog + NASA EONET",
        ],
        "license_note": "IMD/CivicDataLab data: cite sources. IMD gridded data "
                        "may not be redistributed raw. ERA5/POWER/EONET are open.",
    }
    with (DOCS / "dataset_manifest.json").open("w", encoding="utf-8") as fh:
        json.dump(manifest, fh, indent=2)
    with (OUT / "dataset_manifest.json").open("w", encoding="utf-8") as fh:
        json.dump(manifest, fh, indent=2)

    print(f"Training rows: {n_train:,}")
    print(f"Detected event rows: {n_events:,} (cloudburst 1h>=100mm: {n_cloudburst:,})")
    print("Done.")


if __name__ == "__main__":
    main()
