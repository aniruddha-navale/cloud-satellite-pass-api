"""REST API for satellite pass predictions, built on the orbitpass package."""

from __future__ import annotations

import os
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Annotated

from fastapi import FastAPI, HTTPException, Query
from pydantic import BaseModel

from orbitpass.passes import Station, find_passes
from orbitpass.satellite import Satellite, fetch_celestrak, parse_tle

TLE_FILE = os.getenv("TLE_FILE")  # offline mode, used by tests
TLE_GROUP = os.getenv("TLE_GROUP", "stations")
CACHE_SECONDS = int(os.getenv("TLE_CACHE_SECONDS", "3600"))

app = FastAPI(
    title="Satellite Pass API",
    version="0.1.0",
    description="Predicts when a satellite is visible from a ground station (SGP4 + CelesTrak).",
)

_cache: dict[str, tuple[float, list[Satellite]]] = {}


def load_satellites(group: str) -> list[Satellite]:
    """TLEs for a CelesTrak group, cached in memory for CACHE_SECONDS."""
    if TLE_FILE:
        return parse_tle(Path(TLE_FILE).read_text())
    cached = _cache.get(group)
    if cached and time.monotonic() - cached[0] < CACHE_SECONDS:
        return cached[1]
    try:
        sats = fetch_celestrak(group)
    except OSError as exc:
        raise HTTPException(status_code=502, detail=f"Could not download TLEs: {exc}") from exc
    _cache[group] = (time.monotonic(), sats)
    return sats


class PassOut(BaseModel):
    rise: datetime
    culmination: datetime
    set: datetime
    duration_s: float
    max_elevation_deg: float
    rise_azimuth_deg: float
    set_azimuth_deg: float


class PassesOut(BaseModel):
    satellite: str
    norad_id: int
    tle_epoch: datetime
    station: Station
    start: datetime
    hours: float
    min_elevation_deg: float
    passes: list[PassOut]


@app.get("/health")
def health() -> dict:
    return {"status": "ok"}


@app.get("/satellites")
def satellites(group: str = TLE_GROUP) -> dict:
    sats = load_satellites(group)
    return {"group": group, "count": len(sats), "satellites": [s.name for s in sats]}


@app.get("/passes", response_model=PassesOut)
def passes(
    name: Annotated[str, Query(description="Satellite name, e.g. ISS (ZARYA)")] = "ISS (ZARYA)",
    lat: Annotated[float, Query(ge=-90, le=90)] = 49.6116,
    lon: Annotated[float, Query(ge=-180, le=180)] = 6.1319,
    alt_km: Annotated[float, Query(ge=-0.5, le=10)] = 0.3,
    hours: Annotated[float, Query(gt=0, le=168)] = 24.0,
    min_el: Annotated[float, Query(ge=0, le=89)] = 10.0,
    start: datetime | None = None,
    group: str = TLE_GROUP,
):
    matches = [s for s in load_satellites(group) if s.name.strip().upper() == name.strip().upper()]
    if not matches:
        raise HTTPException(status_code=404, detail=f"Satellite '{name}' not found in group '{group}'")
    sat = matches[0]

    start = start or datetime.now(timezone.utc).replace(microsecond=0)
    if start.tzinfo is None:
        start = start.replace(tzinfo=timezone.utc)
    station = Station("station", lat, lon, alt_km)
    found = find_passes(sat, station, start, hours, min_el)

    return PassesOut(
        satellite=sat.name,
        norad_id=sat.norad_id,
        tle_epoch=sat.epoch,
        station=station,
        start=start,
        hours=hours,
        min_elevation_deg=min_el,
        passes=[
            PassOut(
                rise=p.rise,
                culmination=p.culmination,
                set=p.set,
                duration_s=p.duration.total_seconds(),
                max_elevation_deg=round(p.max_elevation, 2),
                rise_azimuth_deg=round(p.rise_azimuth, 1),
                set_azimuth_deg=round(p.set_azimuth, 1),
            )
            for p in found
        ],
    )
