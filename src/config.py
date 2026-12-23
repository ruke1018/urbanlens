"""Central configuration for UrbanLens pilot scope, CRS, and file paths."""

from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
DATA_DIR = PROJECT_ROOT / "data"
RAW_DIR = DATA_DIR / "raw"
INTERIM_DIR = DATA_DIR / "interim"
PROCESSED_DIR = DATA_DIR / "processed"
SQL_DIR = PROJECT_ROOT / "sql"
DOCS_DIR = PROJECT_ROOT / "docs"

# GATE 2 Approved Pilot Districts (4 heterogeneous Seoul districts)
PILOT_DISTRICTS: dict[str, str] = {
    "11440": "마포구",  # Balanced apt + villa + major commercial
    "11200": "성동구",  # High-price / redevelopment apt-heavy
    "11500": "강서구",  # Large-scale villa & jeonse risk benchmark
    "11620": "관악구",  # Aging villa + flood history + youth rental
}

PILOT_GU_CODES = set(PILOT_DISTRICTS.keys())
PILOT_GU_NAMES = set(PILOT_DISTRICTS.values())

# Target housing types approved in GATE 1 & GATE 2
TARGET_HOUSING_TYPES = {"아파트", "연립다세대"}

# Coordinate Reference Systems (Principle 5)
CRS_WGS84 = "EPSG:4326"        # Web map / GeoJSON standard
CRS_KOREA_METRIC = "EPSG:5179" # Korea 2000 / Unified CS (meters) for distance/area/buffer
CRS_SEOUL_COMM = "EPSG:5181"   # Seoul Commercial Area raw CRS

# Seoul bounding box for coordinate sanity checks (EPSG:4326)
SEOUL_BBOX = {
    "min_lon": 126.75,
    "max_lon": 127.20,
    "min_lat": 37.41,
    "max_lat": 37.71,
}

# Pilot district bounding boxes for Overpass OSM queries (south, west, north, east)
PILOT_BBOXES: dict[str, tuple[float, float, float, float]] = {
    "11440": (37.532, 126.865, 37.588, 126.968),  # 마포구
    "11200": (37.530, 127.008, 37.575, 127.075),  # 성동구
    "11500": (37.522, 126.765, 37.590, 126.885),  # 강서구
    "11620": (37.440, 126.895, 37.498, 126.988),  # 관악구
}

HTTP_HEADERS = {
    "User-Agent": "UrbanLens-Portfolio/0.1 (spatial-research; contact: ruke1018@korea.ac.kr)"
}
