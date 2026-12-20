"""Config for the 2026 Assam atmospheric (3-hourly) dataset.

Same 35 Assam districts as the cloudburst dataset. Six variables are pulled
from the Open-Meteo Historical Weather API and resampled to 8 slots per day.
Pure Python standard library only.
"""

from __future__ import annotations

import ssl
import urllib.error
import urllib.request
from datetime import date, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent          # atmospheric_2026/
REPO_ROOT = ROOT.parent                                # ASSAM_CLOUDBRUST_EVENT_DATASETS/
RAW = ROOT / "raw" / "openmeteo"
PROCESSED = ROOT / "processed"
DOCS = ROOT / "docs"
DISTRICTS_CSV = REPO_ROOT / "processed" / "assam_districts.csv"

YEAR = 2026
START_DATE = f"{YEAR}-01-01"
# Archive data usually lags ~1-2 days. Cap at yesterday.
END_DATE = min(date(YEAR, 12, 31), date.today() - timedelta(days=1)).isoformat()

INTERVAL_HOURS = 3
SLOTS_PER_DAY = 24 // INTERVAL_HOURS     # 8
QUARTERS = [
    (f"{YEAR}-01-01", f"{YEAR}-03-31"),
    (f"{YEAR}-04-01", f"{YEAR}-06-30"),
    (f"{YEAR}-07-01", f"{YEAR}-09-30"),
    (f"{YEAR}-10-01", f"{YEAR}-12-31"),
]
BATCH_SIZE = 20

API_URL = "https://archive-api.open-meteo.com/v1/archive"

# Open-Meteo hourly variable -> (friendly column name, unit)
VARIABLES = {
    "pressure_msl": ("pressure_hpa", "hPa"),
    "temperature_2m": ("temperature_c", "degC"),
    "wind_speed_10m": ("wind_speed_kmh", "km/h"),
    "relative_humidity_2m": ("relative_humidity_pct", "%"),
    "dew_point_2m": ("dew_point_c", "degC"),
    "precipitation": ("precipitation_3h_mm", "mm per 3 hours"),
}

USER_AGENT = "AssamAtmospheric2026/1.0 (research; FYP model training)"
RETRIES = 4
RETRY_SLEEP = 2.0
REQUEST_DELAY = 0.25


def ensure_dirs() -> None:
    for d in (ROOT, RAW, PROCESSED, DOCS):
        d.mkdir(parents=True, exist_ok=True)


def open_url(req: urllib.request.Request, timeout: int = 300):
    """urlopen with fallback for machines missing a CA bundle."""
    try:
        return urllib.request.urlopen(req, timeout=timeout)
    except urllib.error.URLError as exc:
        if "CERTIFICATE_VERIFY_FAILED" not in str(exc):
            raise
        context = ssl._create_unverified_context()
        return urllib.request.urlopen(req, timeout=timeout, context=context)
