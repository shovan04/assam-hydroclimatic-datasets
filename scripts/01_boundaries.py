"""Download the Assam district boundary GeoJSON and derive district centroids.

Source: CivicDataLab / IDS-DRR-Assam-Risk-Model (FRIMS Assam maps).
Output: raw/boundaries/assam_districts.geojson
        processed/assam_districts.csv
"""

from __future__ import annotations

import csv
import json
import sys
import urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from config import (GEOJSON_URL, PROCESSED, RAW, USER_AGENT, ensure_dirs,
                    open_url)


def fetch(url: str, path: Path) -> None:
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    with open_url(req, timeout=120) as resp, path.open("wb") as fh:
        fh.write(resp.read())


def ring_area(points: list[tuple[float, float]]) -> float:
    """Signed shoelace area of a ring in degree coordinates."""
    total = 0.0
    for i in range(len(points) - 1):
        x1, y1 = points[i]
        x2, y2 = points[i + 1]
        total += x1 * y2 - x2 * y1
    return total / 2.0


def ring_centroid(points: list[tuple[float, float]]) -> tuple[float, float, float]:
    """Area-weighted centroid of one exterior ring (lon, lat, abs area)."""
    area2 = 0.0
    cx = cy = 0.0
    for i in range(len(points) - 1):
        x1, y1 = points[i]
        x2, y2 = points[i + 1]
        cross = x1 * y2 - x2 * y1
        area2 += cross
        cx += (x1 + x2) * cross
        cy += (y1 + y2) * cross
    if abs(area2) < 1e-12:
        xs = [p[0] for p in points]
        ys = [p[1] for p in points]
        return (sum(xs) / len(xs), sum(ys) / len(ys), 0.0)
    return (cx / (3 * area2), cy / (3 * area2), abs(area2) / 2.0)


def largest_ring(geometry: dict) -> list[tuple[float, float]]:
    kind = geometry.get("type")
    if kind == "Polygon":
        polygons = [geometry["coordinates"]]
    elif kind == "MultiPolygon":
        polygons = geometry["coordinates"]
    else:
        raise ValueError(f"Unexpected geometry: {kind}")
    rings = [poly[0] for poly in polygons if poly]
    return max(rings, key=ring_area)


def main() -> None:
    ensure_dirs()
    dest = RAW / "boundaries" / "assam_districts.geojson"
    if not dest.exists():
        print(f"Downloading boundaries -> {dest}")
        fetch(GEOJSON_URL, dest)
    else:
        print(f"Using cached boundaries: {dest}")

    with dest.open("r", encoding="utf-8") as fh:
        geo = json.load(fh)

    rows = []
    for feature in geo["features"]:
        props = feature.get("properties", {})
        district = (props.get("district") or props.get("DISTRICT") or "").strip()
        if not district:
            continue
        ring = largest_ring(feature["geometry"])
        lon, lat, area = ring_centroid(ring)
        xs = [p[0] for p in ring]
        ys = [p[1] for p in ring]
        rows.append({
            "district": district.title(),
            "latitude": round(lat, 6),
            "longitude": round(lon, 6),
            "bbox_west": round(min(xs), 6),
            "bbox_south": round(min(ys), 6),
            "bbox_east": round(max(xs), 6),
            "bbox_north": round(max(ys), 6),
            "area_deg2": round(area, 8),
        })

    out = PROCESSED / "assam_districts.csv"
    with out.open("w", newline="", encoding="utf-8") as fh:
        writer = csv.DictWriter(fh, fieldnames=list(rows[0].keys()))
        writer.writeheader()
        writer.writerows(rows)
    print(f"Wrote {len(rows)} district centroids -> {out}")


if __name__ == "__main__":
    main()
