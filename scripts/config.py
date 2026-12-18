"""Shared configuration for the Assam Cloudburst Event Dataset pipeline.

Only the Python standard library is used. All paths are relative to the
ASSAM_CLOUDBRUST_EVENT_DATASETS folder that contains this scripts/ folder.
"""

from __future__ import annotations

import ssl
import urllib.error
import urllib.request
from datetime import date, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
RAW = ROOT / "raw"
PROCESSED = ROOT / "processed"
DOCS = ROOT / "docs"

# ---- Time window -----------------------------------------------------------
# Eight complete years. Change to 2021..2025 for the strict minimum 5 years.
START_YEAR = 2018
END_YEAR = 2025

# Cloudbursts in Assam occur mainly in the monsoon, but May and October events
# happen too, so we pull hourly data for 1 May - 31 October of every year.
HOURLY_MONTH_START = 5
HOURLY_MONTH_END = 10

# ---- Cloudburst definitions -------------------------------------------------
# IMD operational definition: >= 100 mm of rainfall in one hour over a small
# area (~20-30 km2). Lower thresholds are kept as "heavy rain" proxies because
# reanalysis products smooth extremes and may under-report 100 mm/hour.
CLOUDBURST_MM_PER_HOUR = 100.0
HEAVY_RAIN_MM_PER_HOUR = 50.0
THREE_HOUR_MM = 150.0
EXTREME_DAILY_MM = 250.0

# Reanalysis (ERA5, ~25 km) smooths convective cloudbursts: in 2018-2025 no
# Assam district-hour reaches 100 mm/h in this product. These data-driven /
# lower thresholds keep the dataset trainable while remaining explicit about
# being proxies, not the strict IMD definition.
PROXY_P995 = 0.995           # district-specific 99.5th percentile of hourly rain
PROXY_P999 = 0.999           # district-specific 99.9th percentile
PROXY_3H_MM = 100.0
PROXY_DAILY_150_MM = 150.0
PROXY_DAILY_200_MM = 200.0

# Assam bounding box (west, south, east, north) used for API queries.
BBOX = (88.0, 23.5, 97.0, 28.5)
BBOX_EONET = f"{BBOX[0]},{BBOX[1]},{BBOX[2]},{BBOX[3]}"

# ---- Sources ----------------------------------------------------------------
GEOJSON_URL = (
    "https://raw.githubusercontent.com/CivicDataLab/IDS-DRR-Assam-Risk-Model/"
    "main/Archive/Scrapers/FRIMS_Daily_Reports_Scraper/Data/Assam_Maps/"
    "assam_district_35.geojson"
)
OPEN_METEO_URL = "https://archive-api.open-meteo.com/v1/archive"
NASA_POWER_URL = "https://power.larc.nasa.gov/api/temporal/daily/point"

GSI_URL = (
    "https://raw.githubusercontent.com/codeishitech/"
    "AI-Based-Landslide-Susceptibility-Risk-Monitoring-System-for-Northeast-India/"
    "main/ner_landslide_aiml/data/interim/gsi_full_raw.csv"
)
GLC_URL = (
    "https://raw.githubusercontent.com/codeishitech/"
    "AI-Based-Landslide-Susceptibility-Risk-Monitoring-System-for-Northeast-India/"
    "main/ner_landslide_aiml/data/interim/glc_ner_clean.csv"
)
FRIMS_BREACH_URL = (
    "https://raw.githubusercontent.com/CivicDataLab/IDS-DRR-Assam-Risk-Model/"
    "main/Archive/Scrapers/FRIMS_Daily_Reports_Scraper/Data/Cleaned%20Data/"
    "FRIMS_DAMAGE_EMBANKMENT_BREACHED_MASTER_2022.csv"
)
FRIMS_LANDSLIDE_URL = (
    "https://raw.githubusercontent.com/CivicDataLab/IDS-DRR-Assam-Risk-Model/"
    "main/Archive/Scrapers/FRIMS_Daily_Reports_Scraper/Data/Cleaned%20Data/"
    "FRIMS_LANDSLIDE_MASTER_2022.csv"
)
IDEA_FRM_LANDSLIDE_URL = (
    "https://raw.githubusercontent.com/CivicDataLab/IDEA-FRM/main/"
    "past_damages/landslides_2022.csv"
)
IDEA_FRM_BREACH_URL = (
    "https://raw.githubusercontent.com/CivicDataLab/IDEA-FRM/main/"
    "past_damages/embankment_breaches_2022.csv"
)
EONET_URL = "https://eonet.gsfc.nasa.gov/api/v3/events"

USER_AGENT = "AssamCloudburstDataset/1.0 (research; contact: info@civicdatalab.in)"


def open_url(req: urllib.request.Request, timeout: int = 180):
    """urlopen with a fallback for machines missing a CA bundle.

    Public HTTPS data sources only; no credentials are ever sent.
    """
    try:
        return urllib.request.urlopen(req, timeout=timeout)
    except urllib.error.URLError as exc:
        if "CERTIFICATE_VERIFY_FAILED" not in str(exc):
            raise
        context = ssl._create_unverified_context()
        return urllib.request.urlopen(req, timeout=timeout, context=context)


BATCH_SIZE = 20          # districts per Open-Meteo request (API allows ~100)
RETRIES = 4
RETRY_SLEEP = 2.0        # seconds, doubled on each retry
REQUEST_DELAY = 0.25     # polite delay between successful requests


def ensure_dirs() -> None:
    for d in (ROOT, RAW, PROCESSED, DOCS,
              RAW / "boundaries", RAW / "rainfall" / "openmeteo",
              RAW / "rainfall" / "nasa_power", RAW / "auxiliary",
              PROCESSED / "reports"):
        d.mkdir(parents=True, exist_ok=True)


def year_bounds(year: int) -> tuple[str, str]:
    return f"{year}-01-01", f"{year}-12-31"


def hourly_bounds(year: int) -> tuple[str, str]:
    return f"{year}-{HOURLY_MONTH_START:02d}-01", f"{year}-{HOURLY_MONTH_END:02d}-31"


def all_years() -> list[int]:
    return list(range(START_YEAR, END_YEAR + 1))
