"""Download auxiliary event data: landslides, embankment breaches, EONET events.

All sources are public APIs or public GitHub raw files. Everything is filtered
to Assam wherever the source is multi-state.

Outputs in processed/:
    assam_landslides_gsi.csv        GSI field-validated inventory, Assam rows
    assam_landslides_glc.csv        NASA Global Landslide Catalog, Assam rows
    assam_landslides.csv            merged landslide events
    assam_embankment_breaches.csv   CivicDataLab FRIMS breach reports (2022)
    assam_frims_landslides.csv      CivicDataLab FRIMS landslide reports (2022)
    assam_eonet_events.csv          NASA EONET flood/landslide events in Assam
"""

from __future__ import annotations

import argparse
import csv
import json
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from config import (BBOX_EONET, END_YEAR, EONET_URL, FRIMS_BREACH_URL,
                    FRIMS_LANDSLIDE_URL, GLC_URL, GSI_URL,
                    IDEA_FRM_BREACH_URL, IDEA_FRM_LANDSLIDE_URL, PROCESSED,
                    RAW, RETRIES, RETRY_SLEEP, START_YEAR, USER_AGENT,
                    ensure_dirs, open_url)


def fetch_bytes(url: str) -> bytes:
    last = None
    for attempt in range(1, RETRIES + 1):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
            with open_url(req, timeout=180) as resp:
                return resp.read()
        except (urllib.error.URLError, TimeoutError) as exc:
            last = exc
            wait = RETRY_SLEEP * (2 ** (attempt - 1))
            print(f"    retry {attempt}/{RETRIES} in {wait}s ({exc})", file=sys.stderr)
            time.sleep(wait)
    raise RuntimeError(f"Download failed: {url}") from last


def csv_source(url: str, filename: str, force: bool) -> Path:
    dest = RAW / "auxiliary" / filename
    if dest.exists() and not force:
        print(f"  cached: {dest.name}")
        return dest
    print(f"  downloading {filename}")
    dest.write_bytes(fetch_bytes(url))
    return dest


def read_csv(path: Path) -> tuple[list[str], list[dict]]:
    with path.open(encoding="utf-8-sig", errors="replace", newline="") as fh:
        rows = list(csv.DictReader(fh))
        fields = list(rows[0].keys()) if rows else []
    return fields, rows


def pick(row: dict, *names: str) -> str:
    for name in names:
        for key in row:
            if key and key.strip().lower() == name.lower():
                return (row[key] or "").strip()
    return ""


def write_rows(path: Path, fields: list[str], rows: list[dict]) -> None:
    with path.open("w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=fields, extrasaction="ignore")
        w.writeheader()
        w.writerows(rows)


def normalize_landslides(path: Path, source: str) -> list[dict]:
    _, rows = read_csv(path)
    out = []
    for i, row in enumerate(rows, 1):
        state = pick(row, "State", "state", "admin_division_name")
        if state.lower() != "assam":
            continue
        raw_date = pick(row, "History", "event_date", "date", "Date")
        out.append({
            "event_id": f"{source}_{i}",
            "source": source,
            "state": "Assam",
            "district": pick(row, "District", "district"),
            "slide_name": pick(row, "Slide_Name", "slide_name", "landslide_category"),
            "latitude": pick(row, "Latitude", "latitude"),
            "longitude": pick(row, "Longitude", "longitude"),
            "event_date_raw": raw_date,
        })
    return out


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--force", action="store_true")
    args = parser.parse_args()
    ensure_dirs()

    print("Landslide inventories")
    gsi = csv_source(GSI_URL, "gsi_full_raw.csv", args.force)
    glc = csv_source(GLC_URL, "glc_ner_clean.csv", args.force)
    gsi_rows = normalize_landslides(gsi, "GSI")
    glc_rows = normalize_landslides(glc, "NASA_GLC")
    fields = ["event_id", "source", "state", "district", "slide_name",
              "latitude", "longitude", "event_date_raw"]
    write_rows(PROCESSED / "assam_landslides_gsi.csv", fields, gsi_rows)
    write_rows(PROCESSED / "assam_landslides_glc.csv", fields, glc_rows)
    write_rows(PROCESSED / "assam_landslides.csv", fields, gsi_rows + glc_rows)
    print(f"  GSI Assam rows: {len(gsi_rows)}, GLC Assam rows: {len(glc_rows)}")

    print("CivicDataLab FRIMS / IDEA-FRM event tables")
    sources = {
        "frims_embankment_breaches_2022.csv": (FRIMS_BREACH_URL, "assam_embankment_breaches.csv"),
        "frims_landslides_2022.csv": (FRIMS_LANDSLIDE_URL, "assam_frims_landslides.csv"),
        "ideafrim_landslides_2022.csv": (IDEA_FRM_LANDSLIDE_URL, None),
        "ideafrim_embankment_breaches_2022.csv": (IDEA_FRM_BREACH_URL, None),
    }
    for filename, (url, processed_name) in sources.items():
        path = csv_source(url, filename, args.force)
        if processed_name:
            hdr, rows = read_csv(path)
            write_rows(PROCESSED / processed_name, hdr, rows)
            print(f"  {processed_name}: {len(rows)} rows")

    print("NASA EONET flood & landslide events (bbox = Assam)")
    params = {
        "category": "floods,landslides",
        "status": "all",
        "bbox": BBOX_EONET,
        "start": f"{START_YEAR}-01-01",
        "end": f"{END_YEAR}-12-31",
        "limit": "1000",
    }
    url = EONET_URL + "?" + urllib.parse.urlencode(params)
    raw_eonet = RAW / "auxiliary" / "eonet_assam.json"
    if not raw_eonet.exists() or args.force:
        raw_eonet.write_bytes(fetch_bytes(url))
    payload = json.loads(raw_eonet.read_text(encoding="utf-8"))
    eonet_rows = []
    for event in payload.get("events", []):
        geometry = event.get("geometry") or []
        latest = geometry[-1] if geometry else {}
        point = latest.get("coordinates") or [None, None]
        eonet_rows.append({
            "event_id": event.get("id", ""),
            "title": event.get("title", ""),
            "category": ",".join(c.get("id", "") for c in event.get("categories", [])),
            "date": latest.get("date", ""),
            "longitude": point[0],
            "latitude": point[1],
            "source_url": event.get("link", ""),
        })
    write_rows(PROCESSED / "assam_eonet_events.csv",
               ["event_id", "title", "category", "date", "longitude", "latitude", "source_url"],
               eonet_rows)
    print(f"  EONET events: {len(eonet_rows)}")
    print("Done.")


if __name__ == "__main__":
    main()
