# Assam Cloudburst Event Datasets

Automated, reproducible dataset pipeline for **cloudburst event detection in Assam, India**.
Everything is scoped to Assam (all districts, bbox `88.0,23.5 – 97.0,28.5`) and covers
**2018–2025 (8 complete years)** — comfortably more than the 5 years required.

> **Definition used:** IMD cloudburst = **≥ 100 mm rainfall in 1 hour** over a small
> area. Important caveat: the ERA5 reanalysis used here (~25 km grid) smooths
> convective bursts — **no Assam district-hour reaches 100 mm/h in 2018–2025**,
> so the strict `label_cloudburst_100mmph` has zero positives. The dataset
> therefore includes **explicit proxy labels** that are trainable: district
> p99.5 / p99.9 hourly percentiles, ≥100 mm/3h, ≥150 mm/day, ≥200 mm/day,
> ≥50 mm/h and ≥250 mm/day. Use a proxy label for modelling and state clearly
> that it is a *cloudburst-like extreme*, not the strict IMD definition.

## Additional dataset

[`atmospheric_2026/`](atmospheric_2026/README.md) contains a second dataset for
the same 35 Assam districts: pressure, temperature, wind speed, humidity, dew
point and precipitation at **3-hour intervals (8 slots/day)** throughout 2026.
It is fetched from the Open-Meteo API by its own scripts and can be joined to
the cloudburst table on `district` + `date`.

## Quick start

```bash
cd ASSAM_CLOUDBRUST_EVENT_DATASETS
python scripts/run_all.py            # downloads + builds everything
python scripts/run_all.py --force    # force re-download
```

No `pip install` needed — pure Python standard library (tested on Python 3.13).
The pipeline resumes: already-downloaded years are skipped unless `--force`.

## Folder layout

```
ASSAM_CLOUDBRUST_EVENT_DATASETS/
├── README.md
├── LICENSE                 # CC BY-NC 4.0 (educational / research use, no selling)
├── NOTICE                  # upstream data credits and their licenses
├── .gitignore
├── scripts/
│   ├── config.py        # all settings: years, thresholds, API URLs
│   ├── 01_boundaries.py    # Assam GeoJSON -> district centroids
│   ├── 02_openmeteo.py     # hourly + daily rainfall API
│   ├── 03_nasa_power.py    # independent daily rainfall API
│   ├── 04_auxiliary.py     # landslides, breaches, EONET
│   ├── 05_build_dataset.py # merge + cloudburst detection + ML table
│   └── run_all.py
├── raw/                    # untouched API responses (gzipped)
│   ├── boundaries/
│   ├── rainfall/{openmeteo,nasa_power,hourly,daily,daily_power}/
│   └── auxiliary/
├── processed/              # analysis-ready CSVs (see below)
└── docs/
    ├── rainfall_manifest.json
    └── dataset_manifest.json
```

## Final datasets (`processed/`)

| File | Grain | What it is |
|---|---|---|
| `assam_hourly_precipitation_2018_2025.csv.gz` | district × hour | All May–Oct hourly rainfall (IST), ~1.1 M rows |
| `assam_daily_rainfall_2018_2025.csv` | district × day | Full-year daily rainfall + 1/3/7/30-day rolling totals |
| `assam_training_dataset_2018_2025.csv` | district × day (May–Oct) | **Main ML table**: 19 features + 9 binary labels |
| `assam_cloudburst_events_2018_2025.csv` | detected event | Only rows where any threshold was crossed, with `event_type` + severity |
| `assam_districts.csv` | district | Centroid + bounding box for all Assam districts |
| `assam_landslides.csv` | event | GSI + NASA GLC landslide points inside Assam |
| `assam_embankment_breaches.csv` | report | CivicDataLab FRIMS breach reports (2022) |
| `assam_frims_landslides.csv` | report | CivicDataLab FRIMS landslide reports (2022) |
| `assam_eonet_events.csv` | event | NASA EONET flood/landslide events in Assam bbox |
| `dataset_manifest.json` | — | Row counts, thresholds, coverage, sources, licenses |

### ML table columns

`district, date, year, month, daily_sum_mm, max_hourly_mm, max_3h_mm,
hours_ge_50mm, hours_ge_100mm, hourly_sum_may_oct_mm, hours_with_data,
lag1d_sum_mm, rolling_3d_sum_mm, rolling_7d_sum_mm, rolling_30d_sum_mm,
gsi_glc_landslide_records_district, landslide_events_7d_proxy,
district_p995_hourly_mm, district_p999_hourly_mm,
label_cloudburst_100mmph, label_heavy_50mmph, label_3hour_150mm,
label_extreme_daily_250mm, label_proxy_extreme_p995,
label_proxy_extreme_p999, label_proxy_3h_100mm,
label_proxy_daily_150mm, label_proxy_daily_200mm`

## Data sources & provenance

Every source is public and needs no API key. All data was restricted to Assam.
The scripts in `scripts/` re-fetch and rebuild everything; raw API responses are
preserved in `raw/` for provenance.

| Source | Endpoint / repository | What was taken | Upstream terms |
|---|---|---|---|
| **Open-Meteo Historical Weather API** | https://archive-api.open-meteo.com/v1/archive | Hourly (May–Oct) + daily (Jan–Dec) precipitation, 2018–2025, for 35 district centroids. ERA5 reanalysis, ~25 km. | Open-Meteo non-commercial API terms; ERA5 © ECMWF/Copernicus C3S (CC BY 4.0) |
| **NASA POWER** | https://power.larc.nasa.gov/api/temporal/daily/point | Independent daily `PRECTOTCORR` cross-check per district, 2018–2025. | NASA data generally public domain; credit NASA POWER |
| **NASA EONET** | https://eonet.gsfc.nasa.gov/api/v3/events | Flood + landslide events inside the Assam bbox, `status=all`, 2018–2025. | NASA / public domain; credit NASA EONET |
| **NASA Global Landslide Catalog** | https://gpm.nasa.gov/landslides/catalog.html | Historical landslide points, filtered to Assam. | NASA; credit NASA GLC |
| **Geological Survey of India** | https://www.gsi.gov.in/ | "Landslide Inventory (Field validated)" points, filtered to Assam. | Government of India / GSI — attribute; check GSI terms before republishing |
| **CivicDataLab — IDS-DRR-Assam-Risk-Model** (formerly **IDEA-FRM**) | https://github.com/CivicDataLab/IDS-DRR-Assam-Risk-Model · https://github.com/CivicDataLab/IDEA-FRM | Assam district boundary GeoJSON; FRIMS 2022 embankment-breach and landslide daily reports; damage tables. | IDEA-FRM content: CC BY 4.0; IDS-DRR code: AGPL-3.0 |
| **SIH NER landslide repo** (host of cleaned GSI/GLC CSVs) | https://github.com/codeishitech/AI-Based-Landslide-Susceptibility-Risk-Monitoring-System-for-Northeast-India | Cleaned GSI and GLC CSV extracts used as the download source. | Credit repository authors + original inventories |

See **NOTICE** for the full attribution list and license notes.

Two things to know about the rainfall source:
- Open-Meteo archive values are **ERA5 reanalysis**, not IMD station gauges. They are
  excellent for trends and model training, but they **under-report the sharpest
  cloudburst peaks** (hence the proxy labels).
- **IMD gridded rainfall (0.25°, 1901–2025) is NOT included** — it is © IMD Pune and
  may not be redistributed. Download it yourself from
  https://www.imdpune.gov.in/cmpg/Griddata/Rainfall_25_NetCDF.html if you need it.
  ASDMA flood-report PDFs and CHIRPS/GPM IMERG are likewise not included.

## Suggested modelling setup

1. **Binary classification:** target `label_proxy_extreme_p995` (286 positives,
   0.55%) or `label_proxy_extreme_p999` (70 positives), both calibrated per
   district. `label_cloudburst_100mmph` has zero positives in ERA5 and should
   only be used with finer data (IMD gauge/radar/GPM IMERG). Drop all label
   columns from X.
2. **Features:** `max_hourly_mm`, `max_3h_mm`, `rolling_1/3/7/30d_sum_mm`,
   `lag1d_sum_mm`, `daily_sum_mm`, `month`. Add DEM slope and drainage density
   from CivicDataLab's `SEM_Input_Consolidated_5Years.csv` if you want static risk.
3. **Validation:** split by **year** (train 2018–2022, test 2023–2025), never random
   rows — otherwise neighbouring days leak between train and test.
4. **Imbalance:** cloudburst days are rare; use class weights / SMOTE and report
   precision-recall AUC, not accuracy.

## License — please read

This repository (compiled datasets, derived CSVs, automation scripts and docs)
is licensed under **CC BY-NC 4.0** — Attribution-NonCommercial 4.0 International.

- **File:** `LICENSE` (summary + terms); official full text at https://creativecommons.org/licenses/by-nc/4.0/legalcode.txt
- **Allowed:** final-year projects, coursework, academic research, teaching and
  **machine-learning model training**; copying, modifying and redistributing with
  credit; publishing trained models and research results derived from the data.
- **Not allowed:** selling, renting, sublicensing or commercially distributing
  the data or this repository, or including it in a paid product/service.
- **Required:** credit this repository **and** the upstream sources in `NOTICE`
  and in the table above; state if you changed the data.

The license covers **this compilation and original code only**. It does not
relicense third-party source data — each upstream source keeps its own terms
(`NOTICE`). If an upstream term conflicts with CC BY-NC 4.0, the upstream term
governs that source. No warranty is provided; this is a research artifact, not
an official early-warning system.

### Suggested citation

> Shovan (2026). *Assam Cloudburst Event Datasets: an automated 2018–2025
> district-level rainfall and extreme-event dataset for cloudburst detection
> model training.* CC BY-NC 4.0.

When presenting results, also cite: Open-Meteo / ECMWF ERA5, NASA POWER,
NASA EONET, NASA Global Landslide Catalog, Geological Survey of India, and
CivicDataLab IDS-DRR-Assam / IDEA-FRM.

## Troubleshooting

- `urllib` certificate errors on `asdma.gov.in`: that portal's SSL chain was
  expired when this was written; PDF labels are optional and are not fetched here.
- If an Open-Meteo batch fails, the script retries 4× with exponential backoff and
  you can simply rerun — completed years are skipped.
- Change the window in `scripts/config.py` (`START_YEAR`, `END_YEAR`,
  `HOURLY_MONTH_START/END`) and rerun `05_build_dataset.py` to rebuild.
