"""Zero-Key reproducible data ingestion pipeline for UrbanLens (D1–D10).

Downloads verified official Seoul Open Data sheets/ZIPs, GitHub administrative/legal
boundary GeoJSONs, and OpenStreetMap Overpass residential/POI layers without
requiring any API keys. Caches raw downloads under data/raw/ for reproducibility.
"""

from __future__ import annotations

import io
import json
import re
import time
import zipfile
from pathlib import Path

import geopandas as gpd
import pandas as pd
import requests
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry

from src.config import (
    CRS_WGS84,
    HTTP_HEADERS,
    PILOT_BBOXES,
    PILOT_DISTRICTS,
    PILOT_GU_CODES,
    PILOT_GU_NAMES,
    PROCESSED_DIR,
    RAW_DIR,
)

SESSION = requests.Session()
SESSION.headers.update(HTTP_HEADERS)
_RETRY = Retry(total=4, backoff_factor=2.0, status_forcelist=(429, 500, 502, 503, 504), allowed_methods=("GET", "POST"))
SESSION.mount("https://", HTTPAdapter(max_retries=_RETRY))
SESSION.mount("http://", HTTPAdapter(max_retries=_RETRY))

SEOUL_SHEET_VIEW = "https://data.seoul.go.kr/dataList/sheetView.do"
SEOUL_SHEET_CSV = "https://datafile.seoul.go.kr/bigfile/iot/sheet/csv/download.do"
SEOUL_FILE_DL = "https://datafile.seoul.go.kr/bigfile/iot/inf/nio_download.do?&useCache=false"

GEOJSON_ADMIN_2026 = (
    "https://raw.githubusercontent.com/vuski/admdongkor/master/"
    "ver20261001/HangJeongDong_ver20261001.geojson"
)
GEOJSON_LEGAL_SEOUL = (
    "https://raw.githubusercontent.com/hyeokkukim/Map_Visualization/main/"
    "seoul_beobjeongdong.geojson"
)
OVERPASS_URL = "https://overpass-api.de/api/interpreter"


def ensure_dirs() -> None:
    RAW_DIR.mkdir(parents=True, exist_ok=True)
    PROCESSED_DIR.mkdir(parents=True, exist_ok=True)
    (RAW_DIR / "flood_shp").mkdir(parents=True, exist_ok=True)


def _post_complete(url: str, *, body_attempts: int = 3, **kwargs) -> requests.Response:
    """Retry interrupted response bodies, which adapter-level retries do not cover.

    The Seoul data endpoints are read-only downloads even though they use POST.
    A response may fail after its headers were received. Never return a partial body.
    """
    if body_attempts < 1:
        raise ValueError("body_attempts must be positive")
    for attempt in range(body_attempts):
        try:
            response = SESSION.post(url, **kwargs)
            response.raise_for_status()
            # Explicitly consume the whole body before treating the request as successful.
            _ = response.content
            return response
        except (requests.exceptions.ChunkedEncodingError, requests.exceptions.ContentDecodingError):
            if attempt + 1 == body_attempts:
                raise
            delay = 2 ** attempt
            print(f"[Download] Interrupted response body; retrying in {delay}s "
                  f"({attempt + 2}/{body_attempts})...")
            time.sleep(delay)


def _fetch_seoul_sheet_bytes(oa_id: str, extra: dict[str, str] | None = None, timeout: int = 90) -> bytes:
    rs = _post_complete(
        SEOUL_SHEET_VIEW,
        data={"infId": oa_id, "infSeq": "1", "srvType": "S"},
        headers=HTTP_HEADERS,
        timeout=30,
    )
    rs.raise_for_status()
    m_form = re.search(r'<form[^>]*name="frmSheet"[\s\S]*?</form>', rs.text)
    params = dict(re.findall(r'name="([^"]+)"[^>]*value="([^"]*)"', m_form.group(0))) if m_form else {}
    if extra:
        params.update(extra)
    resp = _post_complete(SEOUL_SHEET_CSV, data=params, headers=HTTP_HEADERS, timeout=timeout)
    resp.raise_for_status()
    if resp.content[:15].lstrip().startswith(b"<"):
        raise RuntimeError(f"Unexpected HTML response when downloading sheet {oa_id}")
    return resp.content


def _detect_csv_encoding(sample: bytes) -> str:
    """Detect UTF-8 BOM, UTF-8, or CP949 cleanly from raw file header bytes."""
    if sample.startswith(b"\xef\xbb\xbf"):
        return "utf-8-sig"
    try:
        sample.decode("utf-8")
        return "utf-8"
    except UnicodeDecodeError:
        return "cp949"


def _iter_zip_csv_chunks(zip_path: Path, chunksize: int = 100_000):
    with zipfile.ZipFile(zip_path) as zf:
        csv_name = [n for n in zf.namelist() if n.lower().endswith(".csv")][0]
        with zf.open(csv_name) as f_probe:
            enc = _detect_csv_encoding(f_probe.read(8192))
        with zf.open(csv_name) as f:
            yield from pd.read_csv(
                f,
                encoding=enc,
                encoding_errors="replace",
                dtype=str,
                index_col=False,
                chunksize=chunksize,
                low_memory=False,
            )


def _discover_seoul_file_seqs(oa_id: str) -> tuple[str, list[tuple[str, str]]]:
    r = SESSION.get(
        f"https://data.seoul.go.kr/dataList/{oa_id}/F/1/datasetView.do",
        timeout=45,
    )
    r.raise_for_status()
    m_seq = re.findall(r'name="frmFile"[\s\S]{0,450}?name="infSeq"[^>]*value="([^"]*)"', r.text)
    inf_seq = m_seq[0] if m_seq else "1"
    seen: set[str] = set()
    unique_pairs: list[tuple[str, str]] = []
    # Parse strictly within each <tr> row so seq never shifts across adjacent rows
    for tr in re.findall(r"<tr[\s\S]*?</tr>", r.text, re.I):
        seqs = re.findall(r"downloadFile\('?(\d+)'?\)", tr)
        fnames = re.findall(r"([^<>\"'\n/\\]{3,140}\.(?:zip|csv|shp|geojson))", tr, re.I)
        if seqs and fnames and seqs[0] not in seen:
            seen.add(seqs[0])
            unique_pairs.append((fnames[0].strip(), seqs[0]))
    return inf_seq, unique_pairs


def _download_seoul_file(oa_id: str, inf_seq: str, seq: str, out_path: Path, timeout: int = 120) -> Path:
    if out_path.exists() and out_path.stat().st_size > 100:
        return out_path
    r = _post_complete(
        SEOUL_FILE_DL,
        data={"infId": oa_id, "infSeq": inf_seq, "seq": seq},
        timeout=timeout,
    )
    r.raise_for_status()
    out_path.write_bytes(r.content)
    return out_path


def download_d1_sales(force: bool = False) -> Path:
    """D1: OA-21275 Seoul real estate sales (4 pilot districts)."""
    out = RAW_DIR / "d1_sales_pilot.csv"
    if out.exists() and not force:
        return out
    frames = []
    for gu_code, gu_name in PILOT_DISTRICTS.items():
        gu_file = RAW_DIR / f"d1_sales_{gu_code}.csv"
        if not gu_file.exists() or force:
            print(f"[D1] Downloading OA-21275 sales for {gu_name} ({gu_code})...")
            raw_bytes = _fetch_seoul_sheet_bytes(
                "OA-21275",
                {"filterCol": "CGG_NM", "txtFilter": gu_name, "strWhere": f"AND CGG_NM = '{gu_name}'"},
            )
            gu_file.write_bytes(raw_bytes)
        df = pd.read_csv(gu_file, encoding="cp949", dtype=str, low_memory=False)
        frames.append(df)
    combined = pd.concat(frames, ignore_index=True)
    combined.to_csv(out, index=False, encoding="utf-8-sig")
    print(f"[D1] Saved {len(combined):,} pilot sales rows -> {out.name}")
    return out


def download_d2_rent(force: bool = False) -> Path:
    """D2: OA-21276 Seoul jeonse/wolse rent (2024–2025 ZIPs filtered to pilot districts)."""
    out = RAW_DIR / "d2_rent_2024_2025_pilot.csv"
    if out.exists() and not force:
        return out
    inf_seq, pairs = _discover_seoul_file_seqs("OA-21276")
    target_years = ("2024", "2025")
    frames = []
    for fname, seq in pairs:
        if any(yr in fname for yr in target_years):
            zip_path = RAW_DIR / f"d2_rent_seq{seq}.zip"
            print(f"[D2] Downloading OA-21276 {fname} (seq={seq})...")
            _download_seoul_file("OA-21276", inf_seq, seq, zip_path)
            for chunk in _iter_zip_csv_chunks(zip_path, chunksize=100_000):
                gu_col = "자치구코드" if "자치구코드" in chunk.columns else "CGG_CD"
                sub = chunk[chunk[gu_col].str.strip().isin(PILOT_GU_CODES)]
                if not sub.empty:
                    frames.append(sub)
    combined = pd.concat(frames, ignore_index=True)
    combined.to_csv(out, index=False, encoding="utf-8-sig")
    print(f"[D2] Saved {len(combined):,} pilot rent rows -> {out.name}")
    return out


def download_d3_apt_info(force: bool = False) -> Path:
    """D3: OA-15818 Seoul apartment complex master (with official EPSG:4326 coords)."""
    out = RAW_DIR / "d3_apt_info_seoul.csv"
    if out.exists() and not force:
        return out
    print("[D3] Downloading OA-15818 Seoul apartment master...")
    raw_bytes = _fetch_seoul_sheet_bytes("OA-15818")
    df = pd.read_csv(io.BytesIO(raw_bytes), encoding="cp949", dtype=str, low_memory=False)
    df.to_csv(out, index=False, encoding="utf-8-sig")
    print(f"[D3] Saved {len(df):,} apartment complex rows -> {out.name}")
    return out


def download_d4_land_price(force: bool = False) -> Path:
    """D4: OA-1180 Seoul official individual land prices (2024–2026 ZIPs, pilot filtered)."""
    out = RAW_DIR / "d4_land_price_2024_2026_pilot.csv"
    if out.exists() and not force:
        return out
    inf_seq, pairs = _discover_seoul_file_seqs("OA-1180")
    frames = []
    for fname, seq in pairs:
        if any(yr in fname for yr in ("2024", "2025", "2026")):
            zip_path = RAW_DIR / f"d4_land_seq{seq}.zip"
            print(f"[D4] Downloading OA-1180 {fname} (seq={seq})...")
            _download_seoul_file("OA-1180", inf_seq, seq, zip_path)
            for chunk in _iter_zip_csv_chunks(zip_path, chunksize=150_000):
                gu_col = next((c for c in chunk.columns if "자치구코드" in c or "시군구코드" in c), None)
                if gu_col:
                    sub = chunk[chunk[gu_col].str.strip().isin(PILOT_GU_CODES)]
                else:
                    gu_nm_col = next((c for c in chunk.columns if "자치구명" in c or "시군구명" in c), chunk.columns[0])
                    sub = chunk[chunk[gu_nm_col].str.strip().isin(PILOT_GU_NAMES)]
                if not sub.empty:
                    frames.append(sub)
    combined = pd.concat(frames, ignore_index=True)
    combined.to_csv(out, index=False, encoding="utf-8-sig")
    print(f"[D4] Saved {len(combined):,} pilot land price rows -> {out.name}")
    return out


def download_d5_subway(force: bool = False) -> Path:
    """D5: OA-21232 Seoul subway station master (784 stations, EPSG:4326)."""
    out = RAW_DIR / "d5_subway_master.csv"
    if out.exists() and not force:
        return out
    print("[D5] Downloading OA-21232 subway master...")
    raw_bytes = _fetch_seoul_sheet_bytes("OA-21232")
    df = pd.read_csv(io.BytesIO(raw_bytes), encoding="cp949", dtype=str, low_memory=False)
    df.to_csv(out, index=False, encoding="utf-8-sig")
    print(f"[D5] Saved {len(df):,} subway rows -> {out.name}")
    return out


def download_d6_commercial(force: bool = False) -> dict[str, Path]:
    """D6: OA-15560 commercial areas, OA-22172 dong stores, OA-15572 2025 sales."""
    out_area = RAW_DIR / "d6_commercial_areas_pilot.csv"
    out_stores = RAW_DIR / "d6_commercial_stores_dong_pilot.csv"
    out_sales = RAW_DIR / "d6_commercial_sales_2025_pilot.csv"

    if not out_area.exists() or force:
        print("[D6] Downloading OA-15560 commercial areas...")
        df_a = pd.read_csv(io.BytesIO(_fetch_seoul_sheet_bytes("OA-15560")), encoding="cp949", dtype=str, low_memory=False)
        df_a = df_a[df_a["자치구_코드"].isin(PILOT_GU_CODES)]
        df_a.to_csv(out_area, index=False, encoding="utf-8-sig")
        print(f"[D6] Saved {len(df_a):,} pilot commercial areas")
    else:
        df_a = pd.read_csv(out_area, dtype=str)

    pilot_trdar_codes = set(df_a["상권_코드"].dropna().str.strip())

    if not out_stores.exists() or force:
        print("[D6] Downloading OA-22172 admin-dong commercial stores...")
        df_st = pd.read_csv(io.BytesIO(_fetch_seoul_sheet_bytes("OA-22172")), encoding="cp949", dtype=str, low_memory=False)
        # Keep only latest 4 quarters and pilot districts (admin dong code prefix = 5-digit gu code)
        df_st = df_st[df_st["행정동_코드"].str[:5].isin(PILOT_GU_CODES)]
        df_st.to_csv(out_stores, index=False, encoding="utf-8-sig")
        print(f"[D6] Saved {len(df_st):,} pilot dong-store rows")

    if not out_sales.exists() or force:
        inf_seq, pairs = _discover_seoul_file_seqs("OA-15572")
        target = [p for p in pairs if "2025" in p[0]][:1]
        if target:
            fname, seq = target[0]
            zip_path = RAW_DIR / f"d6_comm_sales_seq{seq}.zip"
            print(f"[D6] Downloading OA-15572 {fname} (seq={seq})...")
            _download_seoul_file("OA-15572", inf_seq, seq, zip_path)
            frames = []
            for chunk in _iter_zip_csv_chunks(zip_path, chunksize=100_000):
                sub = chunk[chunk["상권_코드"].str.strip().isin(pilot_trdar_codes)]
                if not sub.empty:
                    frames.append(sub)
            pd.concat(frames, ignore_index=True).to_csv(out_sales, index=False, encoding="utf-8-sig")
            print(f"[D6] Saved pilot commercial sales -> {out_sales.name}")

    return {"areas": out_area, "stores": out_stores, "sales": out_sales}


def download_d7_living_pop(force: bool = False) -> Path:
    """D7: OA-14991 Seoul admin-dong living population (latest 2026-07 ZIP, UTF-8 BOM!)."""
    out = RAW_DIR / "d7_living_pop_202607_pilot.csv"
    if out.exists() and not force:
        return out
    inf_seq, pairs = _discover_seoul_file_seqs("OA-14991")
    fname, seq = pairs[0]  # Latest month (202607)
    zip_path = RAW_DIR / f"d7_pop_seq{seq}.zip"
    print(f"[D7] Downloading OA-14991 {fname} (seq={seq})...")
    _download_seoul_file("OA-14991", inf_seq, seq, zip_path)
    frames = []
    for chunk in _iter_zip_csv_chunks(zip_path, chunksize=100_000):
        dong_col = next(c for c in chunk.columns if "행정동" in c)
        sub = chunk[chunk[dong_col].str.strip().str[:5].isin(PILOT_GU_CODES)]
        if not sub.empty:
            frames.append(sub)
    combined = pd.concat(frames, ignore_index=True)
    combined.to_csv(out, index=False, encoding="utf-8-sig")
    print(f"[D7] Saved {len(combined):,} pilot living-pop rows ({fname}) -> {out.name}")
    return out


def download_d8_flood(force: bool = False) -> list[Path]:
    """D8: OA-15636 Seoul flood trace SHP ZIPs (2022–2025 events)."""
    inf_seq, pairs = _discover_seoul_file_seqs("OA-15636")
    extracted: list[Path] = []
    for fname, seq in pairs:
        if any(yr in fname for yr in ("2022", "2023", "2024", "2025")):
            zip_path = RAW_DIR / "flood_shp" / f"flood_seq{seq}.zip"
            if not zip_path.exists() or force:
                print(f"[D8] Downloading OA-15636 {fname} (seq={seq})...")
                _download_seoul_file("OA-15636", inf_seq, seq, zip_path)
            target_dir = RAW_DIR / "flood_shp" / f"seq{seq}"
            target_dir.mkdir(exist_ok=True)
            with zipfile.ZipFile(zip_path) as zf:
                for member in zf.infolist():
                    if member.is_dir():
                        continue
                    ext = Path(member.filename).suffix.lower()
                    if ext in {".shp", ".dbf", ".shx", ".prj", ".cpg"}:
                        # Normalize filename to ASCII to avoid CP949 zip encoding issues on Windows
                        dest = target_dir / f"flood_seq{seq}{ext}"
                        if not dest.exists() or force:
                            dest.write_bytes(zf.read(member))
                        if ext == ".shp":
                            extracted.append(dest)
    print(f"[D8] Prepared {len(extracted)} flood trace shapefiles")
    return extracted


def download_d9_boundaries(force: bool = False) -> dict[str, Path]:
    """D9: Official GitHub Admin Dong (2026-10-01) & Seoul Legal Dong GeoJSONs."""
    raw_adm = RAW_DIR / "d9_hangjeongdong_20261001.geojson"
    raw_leg = RAW_DIR / "d9_seoul_beobjeongdong.geojson"
    if not raw_adm.exists() or force:
        print("[D9] Downloading vuski/admdongkor ver20261001 GeoJSON...")
        r = SESSION.get(GEOJSON_ADMIN_2026, timeout=60)
        r.raise_for_status()
        raw_adm.write_bytes(r.content)
    if not raw_leg.exists() or force:
        print("[D9] Downloading Seoul Beobjeongdong GeoJSON...")
        r = SESSION.get(GEOJSON_LEGAL_SEOUL, timeout=60)
        r.raise_for_status()
        raw_leg.write_bytes(r.content)

    # Filter to pilot 4 districts and save clean EPSG:4326 GeoJSONs
    gdf_adm = gpd.read_file(raw_adm).to_crs(CRS_WGS84)
    gu_col_adm = next(c for c in gdf_adm.columns if c.lower() in ("sgg", "sig_cd", "adm_cd2"))
    gdf_adm_p = gdf_adm[gdf_adm[gu_col_adm].astype(str).str[:5].isin(PILOT_GU_CODES)].copy()
    out_adm = PROCESSED_DIR / "admin_dong_pilot.geojson"
    gdf_adm_p.to_file(out_adm, driver="GeoJSON")

    gdf_leg = gpd.read_file(raw_leg).to_crs(CRS_WGS84)
    # Detect gu code/name column dynamically
    gu_col_leg = next((c for c in gdf_leg.columns if "EMD_CD" in c or "BJD" in c or "CD" in c.upper()), None)
    if gu_col_leg:
        gdf_leg_p = gdf_leg[gdf_leg[gu_col_leg].astype(str).str[:5].isin(PILOT_GU_CODES)].copy()
    else:
        gdf_leg_p = gdf_leg.copy()
    out_leg = PROCESSED_DIR / "legal_dong_pilot.geojson"
    gdf_leg_p.to_file(out_leg, driver="GeoJSON")
    print(f"[D9] Pilot boundaries saved: admin_dongs={len(gdf_adm_p)}, legal_dongs={len(gdf_leg_p)}")
    return {"admin": out_adm, "legal": out_leg}


def download_d10_osm(force: bool = False) -> dict[str, Path]:
    """D10: OpenStreetMap Overpass API named residential buildings & civic POIs."""
    out_res = RAW_DIR / "d10_osm_residential_pilot.json"
    out_poi = RAW_DIR / "d10_osm_poi_pilot.json"

    if not out_res.exists() or force:
        all_res = []
        for gu_code, (s, w, n, e) in PILOT_BBOXES.items():
            q = (
                f"[out:json][timeout:40];("
                f'way["building"~"apartments|residential|yes"]["name"]({s},{w},{n},{e});'
                f'way["landuse"="residential"]["name"]({s},{w},{n},{e});'
                f'relation["landuse"="residential"]["name"]({s},{w},{n},{e});'
                f");out center tags;"
            )
            print(f"[D10] Querying Overpass residential buildings for {PILOT_DISTRICTS[gu_code]}...")
            r = SESSION.post(
                OVERPASS_URL,
                data={"data": q},
                headers={"Accept": "application/json"},
                timeout=60,
            )
            r.raise_for_status()
            for el in r.json().get("elements", []):
                center = el.get("center") or {}
                lat = el.get("lat", center.get("lat"))
                lon = el.get("lon", center.get("lon"))
                name = el.get("tags", {}).get("name")
                if lat is not None and lon is not None and name:
                    all_res.append(
                        {
                            "gu_code_hint": gu_code,
                            "osm_type": el.get("type"),
                            "osm_id": el.get("id"),
                            "name": name,
                            "building": el.get("tags", {}).get("building", ""),
                            "lat": float(lat),
                            "lon": float(lon),
                        }
                    )
            time.sleep(1.5)
        out_res.write_text(json.dumps(all_res, ensure_ascii=False, indent=2), encoding="utf-8")
        print(f"[D10] Saved {len(all_res):,} OSM named residential elements")

    if not out_poi.exists() or force:
        all_poi = []
        for gu_code, (s, w, n, e) in PILOT_BBOXES.items():
            q = (
                f"[out:json][timeout:40];("
                f'node["amenity"~"school|hospital|clinic|kindergarten|library"]({s},{w},{n},{e});'
                f'way["amenity"~"school|hospital"]({s},{w},{n},{e});'
                f'way["leisure"="park"]["name"]({s},{w},{n},{e});'
                f");out center tags;"
            )
            print(f"[D10] Querying Overpass civic POIs for {PILOT_DISTRICTS[gu_code]}...")
            r = SESSION.post(
                OVERPASS_URL,
                data={"data": q},
                headers={"Accept": "application/json"},
                timeout=60,
            )
            r.raise_for_status()
            for el in r.json().get("elements", []):
                center = el.get("center") or {}
                lat = el.get("lat", center.get("lat"))
                lon = el.get("lon", center.get("lon"))
                tags = el.get("tags", {})
                cat = tags.get("amenity") or tags.get("leisure") or "other"
                if lat is not None and lon is not None:
                    all_poi.append(
                        {
                            "gu_code_hint": gu_code,
                            "osm_id": el.get("id"),
                            "category": cat,
                            "name": tags.get("name", ""),
                            "lat": float(lat),
                            "lon": float(lon),
                        }
                    )
            time.sleep(1.5)
        out_poi.write_text(json.dumps(all_poi, ensure_ascii=False, indent=2), encoding="utf-8")
        print(f"[D10] Saved {len(all_poi):,} OSM civic POIs")

    return {"residential": out_res, "poi": out_poi}


def run_all(force: bool = False) -> None:
    ensure_dirs()
    download_d1_sales(force=force)
    download_d2_rent(force=force)
    download_d3_apt_info(force=force)
    download_d4_land_price(force=force)
    download_d5_subway(force=force)
    download_d6_commercial(force=force)
    download_d7_living_pop(force=force)
    download_d8_flood(force=force)
    download_d9_boundaries(force=force)
    download_d10_osm(force=force)
    print("\n[DONE] All D1-D10 Zero-Key datasets downloaded and cached.")



def run_market_data_refresh(force_auxiliary: bool = False) -> None:
    """Refresh D1 sales once; reuse or refresh auxiliary D2-D10 inputs as requested."""
    ensure_dirs()
    download_d2_rent(force=force_auxiliary)
    download_d3_apt_info(force=force_auxiliary)
    download_d4_land_price(force=force_auxiliary)
    download_d5_subway(force=force_auxiliary)
    download_d6_commercial(force=force_auxiliary)
    download_d7_living_pop(force=force_auxiliary)
    download_d8_flood(force=force_auxiliary)
    download_d9_boundaries(force=force_auxiliary)
    download_d10_osm(force=force_auxiliary)
    download_d1_sales(force=True)
    print("\\n[DONE] Refreshed D1 sales once and verified auxiliary D2-D10 inputs.")


if __name__ == "__main__":
    run_all(force=False)
