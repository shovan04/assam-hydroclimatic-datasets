# Assam Atmospheric Data 2026 (3-hourly)

A new dataset inside the `ASSAM_CLOUDBRUST_EVENT_DATASETS` repository. It uses the
**same 35 Assam districts** as the cloudburst dataset and provides six atmospheric
variables at **3-hour intervals — 8 readings per day — for every column**.

## Variables

| Parameter | Column (3-hourly file) | Unit | How sampled |
|---|---|---|---|
| Pressure (mean sea level) | `pressure_hpa` | hPa | Instant at 00, 03, 06, 09, 12, 15, 18, 21 IST |
| Temperature (2 m) | `temperature_c` | °C | Instant at each slot |
| Wind speed (10 m) | `wind_speed_kmh` | km/h | Instant at each slot |
| Relative humidity (2 m) | `relative_humidity_pct` | % | Instant at each slot |
| Dew point (2 m) | `dew_point_c` | °C | Instant at each slot |
| Precipitation | `precipitation_3h_mm` | mm / 3 h | **Sum** over each 3-hour window |

## Quick start

```bash
cd ASSAM_CLOUDBRUST_EVENT_DATASETS/atmospheric_2026
python scripts/run_all.py            # fetch + build
python scripts/run_all.py --force    # re-download
```

No API key and no `pip install` — pure Python standard library. Re-running skips
cached raw responses unless `--force` is passed. Coverage is 2026-01-01 up to
yesterday (the archive lags a day or two); the exact range is written to
`processed/dataset_manifest.json`.

## Output files (`processed/`)

| File | Grain | Shape | Use |
|---|---|---|---|
| `assam_atmospheric_3hourly_2026.csv` | district × 3-hour slot | ~100k rows × 10 cols | Main modelling table; easy to join to daily cloudburst labels |
| `assam_atmospheric_daily_wide_2026.csv` | district × day | ~12k rows × 55 cols | One row per district-day with 8 columns per parameter (`pressure_hpa_00` … `precipitation_3h_mm_21`) plus `precipitation_24h_mm` |
| `dataset_manifest.json` | — | — | Coverage, units, aggregation rules, source, license |

Raw API responses (gzipped JSON, with the exact request URL and district list) are
kept in `raw/openmeteo/` for reproducibility.

## Data source

- **Open-Meteo Historical Weather API** — https://archive-api.open-meteo.com/v1/archive
- Underlying reanalysis: **ECMWF ERA5**, via Open-Meteo; hourly variables
  `pressure_msl`, `temperature_2m`, `wind_speed_10m`, `relative_humidity_2m`,
  `dew_point_2m`, `precipitation`; timezone `Asia/Kolkata`.
- No key required. See the repository-level `NOTICE` for upstream credits and
  license notes (ERA5 © ECMWF/Copernicus C3S, generally CC BY 4.0; Open-Meteo's
  API has non-commercial terms).

## Caveats

- 2026 is **incomplete** and the ERA5 archive copy may be provisional — values
  can be revised by the provider. Re-run with `--force` later to refresh.
- These are gridded reanalysis values (~25 km), not station observations. They
  are useful as model features but under-report sharp convective rainfall peaks.
- To merge with the cloudburst target: join on `district` + `date` (the 3-hourly
  file has `date`; aggregate slots per day if you need a daily feature vector).

## License

Same as the parent repository: **CC BY-NC 4.0** — free for final-year projects,
coursework, research and model training with attribution; **not for sale or
commercial use**. See `../../LICENSE`.
