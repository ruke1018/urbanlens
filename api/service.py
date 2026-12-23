"""Data access & analytics service layer backed strictly by DuckDB Mart & verified artifacts."""

from __future__ import annotations

import json
import math
from functools import lru_cache
from typing import Any

import duckdb
import pandas as pd

from src.config import PILOT_DISTRICTS, PROCESSED_DIR
from src.models.similarity import find_similar_complexes

DB_PATH = PROCESSED_DIR / "urbanlens.duckdb"


def _clean_json(obj: Any) -> Any:
    """Recursively replace NaN/Inf with None so JSON serialization is strictly RFC 8259 valid."""
    if isinstance(obj, float):
        return None if (math.isnan(obj) or math.isinf(obj)) else obj
    if isinstance(obj, dict):
        return {k: _clean_json(v) for k, v in obj.items()}
    if isinstance(obj, list):
        return [_clean_json(v) for v in obj]
    return obj


class UrbanLensService:
    """Single source of truth for API, Web Product, Grounded Agent, and MCP Server."""

    def __init__(self) -> None:
        self._val_df: pd.DataFrame | None = None

    def _connect(self) -> duckdb.DuckDBPyConnection:
        if not DB_PATH.exists():
            from src.ingestion.build_mart import build_data_mart
            build_data_mart()
        return duckdb.connect(str(DB_PATH), read_only=True)

    @property
    def val_df(self) -> pd.DataFrame:
        if self._val_df is None:
            con = self._connect()
            self._val_df = con.execute("SELECT * FROM mart.complex_valuation_risk").df()
            con.close()
        return self._val_df

    def search_complexes(
        self,
        q: str = "",
        gu_code: str | None = None,
        housing_type: str | None = None,
        risk_tier: str | None = None,
        geo_precision_tier: str | None = None,
        limit: int = 30,
    ) -> list[dict[str, Any]]:
        con = self._connect()
        clauses = ["1=1"]
        params: list[Any] = []
        if q.strip():
            clauses.append("(building_name ILIKE ? OR legal_dong_name ILIKE ? OR gu_name ILIKE ? OR complex_key = ?)")
            like = f"%{q.strip()}%"
            params.extend([like, like, like, q.strip()])
        if gu_code:
            clauses.append("gu_code = ?")
            params.append(gu_code)
        if housing_type:
            clauses.append("housing_type = ?")
            params.append(housing_type)
        if risk_tier:
            clauses.append("risk_tier = ?")
            params.append(risk_tier.upper())
        if geo_precision_tier:
            clauses.append("geo_precision_tier = ?")
            params.append(geo_precision_tier.upper())

        sql = f"""
            SELECT
                complex_key, gu_code, gu_name, legal_dong_name, admin_dong_name,
                housing_type, building_name, build_year, building_age_2026,
                tx_count_total, tx_count_12m, is_sparse_12m,
                median_unit_price_manwon_m2, pred_unit_price_p10, pred_unit_price_p50, pred_unit_price_p90,
                pi80_rel_width, actual_vs_pred_gap_pct, jeonse_to_sale_ratio,
                geo_precision_tier, lon, lat, dist_subway_m, nearest_subway_name,
                point_in_flood_zone, flood_exposure_best, risk_score, risk_tier
            FROM mart.complex_valuation_risk
            WHERE {' AND '.join(clauses)}
            ORDER BY tx_count_total DESC
            LIMIT ?
        """
        params.append(min(max(limit, 1), 200))
        rows = con.execute(sql, params).df().to_dict(orient="records")
        con.close()
        return _clean_json(rows)

    def get_regions(self, gu_code: str | None = None) -> dict[str, Any]:
        con = self._connect()
        where = "WHERE gu_code = ?" if gu_code else ""
        params = [gu_code] if gu_code else []

        gu_stats = con.execute(
            f"""
            SELECT
                gu_code, gu_name, housing_type,
                COUNT(*) AS complex_cnt,
                SUM(tx_count_total) AS tx_total,
                SUM(tx_count_12m) AS tx_12m,
                ROUND(AVG(CASE WHEN is_sparse_12m THEN 1.0 ELSE 0.0 END), 4) AS sparse_ratio,
                ROUND(QUANTILE_CONT(median_unit_price_manwon_m2, 0.5), 1) AS median_unit_price,
                ROUND(AVG(jeonse_to_sale_ratio), 4) AS avg_jeonse_ratio,
                ROUND(AVG(risk_score), 1) AS avg_risk_score,
                SUM(CASE WHEN risk_tier = 'HIGH' THEN 1 ELSE 0 END) AS high_risk_cnt
            FROM mart.complex_valuation_risk
            {where}
            GROUP BY gu_code, gu_name, housing_type
            ORDER BY gu_code, housing_type
            """,
            params,
        ).df().to_dict(orient="records")

        dong_stats = con.execute(
            f"""
            SELECT * FROM mart.mart_region_summary
            {where}
            ORDER BY tx_total DESC
            LIMIT 60
            """,
            params,
        ).df().to_dict(orient="records")
        con.close()
        return _clean_json(
            {
                "pilot_districts": PILOT_DISTRICTS,
                "district_summary": gu_stats,
                "legal_dong_summary": dong_stats,
            }
        )

    def get_complex_profile(self, complex_key: str) -> dict[str, Any] | None:
        con = self._connect()
        df = con.execute(
            "SELECT * FROM mart.complex_valuation_risk WHERE complex_key = ?",
            [complex_key],
        ).df()
        con.close()
        if df.empty:
            return None
        rec = _clean_json(df.iloc[0].to_dict())
        try:
            rec["risk_reasons"] = json.loads(rec.get("risk_reasons_json") or "[]")
        except Exception:
            rec["risk_reasons"] = []

        # Attach transparent price decomposition context relative to district median
        gu_same = self.val_df[
            (self.val_df["gu_code"] == rec["gu_code"]) & (self.val_df["housing_type"] == rec["housing_type"])
        ]
        gu_med = float(gu_same["median_unit_price_manwon_m2"].median()) if not gu_same.empty else None
        rec["district_type_median_unit_price"] = round(gu_med, 1) if gu_med else None
        if gu_med and rec.get("median_unit_price_manwon_m2"):
            rec["premium_vs_district_pct"] = round((rec["median_unit_price_manwon_m2"] - gu_med) / gu_med * 100.0, 1)
        else:
            rec["premium_vs_district_pct"] = None
        return _clean_json(rec)

    def get_complex_transactions(self, complex_key: str, limit: int = 100) -> dict[str, Any]:
        con = self._connect()
        sales = con.execute(
            """
            SELECT
                deal_id, deal_date, deal_year, price_manwon, area_m2,
                unit_price_manwon_m2, floor, deal_type, is_direct_deal,
                is_price_outlier, land_price_won_m2
            FROM stg.sales_clean
            WHERE complex_key = ?
            ORDER BY deal_date DESC
            LIMIT ?
            """,
            [complex_key, min(max(limit, 1), 300)],
        ).df().to_dict(orient="records")

        jeonse = con.execute(
            """
            SELECT rent_year, jeonse_tx_count, jeonse_median_deposit_manwon, jeonse_median_per_m2
            FROM stg.rent_summary_pnu
            WHERE complex_key = ?
            ORDER BY rent_year DESC
            """,
            [complex_key],
        ).df().to_dict(orient="records")
        con.close()
        return _clean_json(
            {
                "complex_key": complex_key,
                "sales_count": len(sales),
                "sales": sales,
                "jeonse_annual_summary": jeonse,
            }
        )

    def get_similar_complexes(self, complex_key: str, top_k: int = 5, same_district: bool = False) -> list[dict[str, Any]]:
        return _clean_json(find_similar_complexes(self.val_df, complex_key, top_k=top_k, same_district_only=same_district))

    def compare_complexes(self, complex_keys: list[str]) -> list[dict[str, Any]]:
        out = []
        for k in complex_keys[:6]:
            prof = self.get_complex_profile(k.strip())
            if prof:
                out.append(prof)
        return out

    @lru_cache(maxsize=8)
    def get_geojson_layer(self, layer: str) -> dict[str, Any]:
        layer_map = {
            "h3_res8": PROCESSED_DIR / "h3_res8_pilot.geojson",
            "legal_dong": PROCESSED_DIR / "legal_dong_pilot.geojson",
            "admin_dong": PROCESSED_DIR / "admin_dong_pilot.geojson",
            "flood": PROCESSED_DIR / "flood_zones_pilot.geojson",
        }
        if layer == "complexes":
            # Build enriched GeoJSON of all BUILDING_EXACT complexes with live Risk Tier & Valuation!
            ex = self.val_df[self.val_df["geo_precision_tier"] == "BUILDING_EXACT"].copy()
            feats = []
            for _, r in ex.iterrows():
                props = _clean_json(
                    {
                        "complex_key": r["complex_key"],
                        "building_name": r["building_name"],
                        "gu_code": r["gu_code"],
                        "gu_name": r["gu_name"],
                        "legal_dong_name": r["legal_dong_name"],
                        "housing_type": r["housing_type"],
                        "median_unit_price_manwon_m2": r["median_unit_price_manwon_m2"],
                        "pred_unit_price_p50": r["pred_unit_price_p50"],
                        "risk_score": r["risk_score"],
                        "risk_tier": r["risk_tier"],
                        "tx_count_12m": int(r["tx_count_12m"]),
                        "dist_subway_m": r["dist_subway_m"],
                        "point_in_flood_zone": bool(r["point_in_flood_zone"]),
                    }
                )
                feats.append(
                    {
                        "type": "Feature",
                        "geometry": {"type": "Point", "coordinates": [float(r["lon"]), float(r["lat"])]},
                        "properties": props,
                    }
                )
            return {"type": "FeatureCollection", "features": feats}
        if layer not in layer_map:
            raise ValueError(f"Unknown GeoJSON layer: {layer}")
        return json.loads(layer_map[layer].read_text(encoding="utf-8"))

    def get_spatial_maup(self) -> dict[str, Any]:
        return json.loads((PROCESSED_DIR / "spatial_maup_results.json").read_text(encoding="utf-8"))

    def get_statistical_analysis(self) -> dict[str, Any]:
        return json.loads((PROCESSED_DIR / "eda_statistical_results.json").read_text(encoding="utf-8"))

    def get_model_summary(self) -> dict[str, Any]:
        return json.loads((PROCESSED_DIR / "model_validation_report.json").read_text(encoding="utf-8"))

    def get_dq_summary(self) -> dict[str, Any]:
        return json.loads((PROCESSED_DIR / "dq_report.json").read_text(encoding="utf-8"))


service = UrbanLensService()
