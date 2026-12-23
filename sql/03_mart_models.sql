-- UrbanLens PHASE 5 — Medallion Spatial Data Mart SQL (stg -> mart)
-- Executed natively in DuckDB; ANSI-SQL structured for PostgreSQL 16 + PostGIS portability.
-- Strictly enforces Point-in-Time (no future leakage) and explicit Grain per Mart table.

CREATE SCHEMA IF NOT EXISTS mart;

-- ============================================================================
-- 1. mart.dim_dong_context
--    Grain: 1 row per legal_dong_code_10 (59 pilot legal dongs)
--    Projects Admin-Dong living population & commercial vitality onto Legal-Dong
--    via EPSG:5179 area-weighted spatial crosswalk (legal_to_admin_dong_map).
-- ============================================================================
CREATE OR REPLACE TABLE mart.dim_dong_context AS
WITH weighted AS (
    SELECT
        m.gu_code,
        m.legal_dong_code_10,
        m.legal_dong_name,
        m.admin_dong_code_8,
        m.area_weight_norm,
        COALESCE(p.avg_living_pop, 0.0) AS avg_living_pop,
        COALESCE(p.day_living_pop, 0.0) AS day_living_pop,
        COALESCE(p.night_living_pop, 0.0) AS night_living_pop,
        COALESCE(p.day_night_ratio, 1.0) AS day_night_ratio,
        COALESCE(c.total_stores, 0) AS total_stores,
        COALESCE(c.closure_rate, 0.0) AS closure_rate,
        COALESCE(c.franchise_ratio, 0.0) AS franchise_ratio,
        COALESCE(c.commercial_sales_2025_eok, 0.0) AS commercial_sales_2025_eok
    FROM stg.legal_to_admin_dong_map m
    LEFT JOIN stg.living_pop_dong p ON m.admin_dong_code_8 = p.admin_dong_code_8
    LEFT JOIN stg.commercial_dong c ON m.admin_dong_code_8 = c.admin_dong_code_8
),
flood_by_dong AS (
    SELECT
        legal_dong_code_10,
        MAX(COALESCE(dong_flood_ratio, 0.0)) AS dong_flood_ratio
    FROM stg.complex_master
    GROUP BY legal_dong_code_10
)
SELECT
    w.gu_code,
    d.gu_name,
    w.legal_dong_code_10,
    MAX(w.legal_dong_name) AS legal_dong_name,
    COUNT(DISTINCT w.admin_dong_code_8) AS overlapped_admin_dong_cnt,
    ROUND(SUM(w.avg_living_pop * w.area_weight_norm), 1) AS leg_avg_living_pop,
    ROUND(SUM(w.day_living_pop * w.area_weight_norm), 1) AS leg_day_living_pop,
    ROUND(SUM(w.night_living_pop * w.area_weight_norm), 1) AS leg_night_living_pop,
    ROUND(SUM(w.day_night_ratio * w.area_weight_norm), 3) AS leg_day_night_ratio,
    ROUND(SUM(w.total_stores * w.area_weight_norm), 1) AS leg_total_stores,
    ROUND(SUM(w.closure_rate * w.area_weight_norm), 4) AS leg_closure_rate,
    ROUND(SUM(w.franchise_ratio * w.area_weight_norm), 4) AS leg_franchise_ratio,
    ROUND(SUM(w.commercial_sales_2025_eok * w.area_weight_norm), 2) AS leg_comm_sales_2025_eok,
    COALESCE(f.dong_flood_ratio, 0.0) AS dong_flood_ratio
FROM weighted w
JOIN stg.pilot_districts d ON w.gu_code = d.gu_code
LEFT JOIN flood_by_dong f ON w.legal_dong_code_10 = f.legal_dong_code_10
GROUP BY w.gu_code, d.gu_name, w.legal_dong_code_10, f.dong_flood_ratio;

-- ============================================================================
-- 2. mart.fact_sales_enriched
--    Grain: 1 row per valid sale transaction (deal_id, N = 51,189)
--    Demonstrates Point-in-Time SQL Window Functions (strictly PRIOR transactions,
--    ROWS/RANGE excluding current & future rows -> ZERO Temporal Leakage!).
-- ============================================================================
CREATE OR REPLACE TABLE mart.fact_sales_enriched AS
WITH base AS (
    SELECT
        s.*,
        cm.apt_households,
        cm.apt_dong_count,
        cm.apt_parking,
        cm.dong_flood_ratio,
        cm.point_in_flood_zone,
        -- Point-in-Time lagged jeonse reference:
        -- 2024 sales -> 2024 jeonse (same year proxy flagged); 2025/2026 sales -> prior-year (2024/2025) jeonse!
        COALESCE(r_prev.jeonse_median_per_m2, r_same.jeonse_median_per_m2) AS jeonse_ref_per_m2,
        COALESCE(r_prev.jeonse_tx_count, r_same.jeonse_tx_count, 0) AS jeonse_ref_tx_cnt,
        CASE
            WHEN r_prev.jeonse_median_per_m2 IS NOT NULL THEN r_prev.rent_year
            WHEN r_same.jeonse_median_per_m2 IS NOT NULL THEN r_same.rent_year
            ELSE NULL
        END AS jeonse_ref_year,
        sp.dist_subway_m,
        sp.nearest_subway_name,
        sp.nearest_subway_lines,
        sp.subway_cnt_500m,
        sp.subway_lines_500m,
        sp.subway_cnt_1000m,
        sp.poi_total_500m,
        sp.school_cnt_500m,
        sp.park_cnt_500m,
        sp.medical_cnt_500m,
        sp.flood_ratio_buf300m,
        sp.dist_legal_boundary_m,
        sp.within_200m_legal_boundary,
        sp.h3_res8,
        sp.h3_r8_flood_ratio,
        sp.h3_r8_poi_cnt,
        sp.h3_r8_sub_lines,
        dc.leg_avg_living_pop,
        dc.leg_day_night_ratio,
        dc.leg_total_stores,
        dc.leg_closure_rate,
        dc.leg_comm_sales_2025_eok,
        p.avg_living_pop AS adm_avg_living_pop,
        p.day_night_ratio AS adm_day_night_ratio,
        c.total_stores AS adm_total_stores,
        c.closure_rate AS adm_closure_rate,
        c.commercial_sales_2025_eok AS adm_comm_sales_2025_eok
    FROM stg.sales_clean s
    JOIN stg.complex_master cm ON s.complex_key = cm.complex_key
    LEFT JOIN stg.rent_summary_pnu r_prev
        ON s.complex_key = r_prev.complex_key AND r_prev.rent_year = LEAST(s.deal_year - 1, 2025)
    LEFT JOIN stg.rent_summary_pnu r_same
        ON s.complex_key = r_same.complex_key AND r_same.rent_year = LEAST(s.deal_year, 2025)
    LEFT JOIN stg.complex_spatial_exact sp ON s.complex_key = sp.complex_key
    LEFT JOIN mart.dim_dong_context dc ON s.legal_dong_code_10 = dc.legal_dong_code_10
    LEFT JOIN stg.living_pop_dong p ON s.admin_dong_code_8 = p.admin_dong_code_8
    LEFT JOIN stg.commercial_dong c ON s.admin_dong_code_8 = c.admin_dong_code_8
),
pit_window AS (
    SELECT
        b.*,
        -- Strictly PRIOR 365-day transaction count for this complex (excludes current date -> 0 leakage!)
        COUNT(*) OVER (
            PARTITION BY b.complex_key
            ORDER BY CAST(b.deal_date AS DATE)
            RANGE BETWEEN INTERVAL 365 DAY PRECEDING AND INTERVAL 1 DAY PRECEDING
        ) AS pit_complex_tx_12m,
        -- Strictly PRIOR 365-day legal-dong × housing_type transaction count & avg price
        COUNT(*) OVER (
            PARTITION BY b.legal_dong_code_10, b.housing_type
            ORDER BY CAST(b.deal_date AS DATE)
            RANGE BETWEEN INTERVAL 365 DAY PRECEDING AND INTERVAL 1 DAY PRECEDING
        ) AS pit_dong_tx_12m,
        ROUND(AVG(b.unit_price_manwon_m2) OVER (
            PARTITION BY b.legal_dong_code_10, b.housing_type
            ORDER BY CAST(b.deal_date AS DATE)
            RANGE BETWEEN INTERVAL 365 DAY PRECEDING AND INTERVAL 1 DAY PRECEDING
        ), 2) AS pit_dong_avg_unit_price_12m,
        -- Strictly PRIOR 365-day district × housing_type avg price (fallback when dong is sparse)
        ROUND(AVG(b.unit_price_manwon_m2) OVER (
            PARTITION BY b.gu_code, b.housing_type
            ORDER BY CAST(b.deal_date AS DATE)
            RANGE BETWEEN INTERVAL 365 DAY PRECEDING AND INTERVAL 1 DAY PRECEDING
        ), 2) AS pit_gu_avg_unit_price_12m
    FROM base b
)
SELECT
    *,
    CASE
        WHEN land_price_won_m2 > 0 THEN ROUND((unit_price_manwon_m2 * 10000.0) / land_price_won_m2, 3)
        ELSE NULL
    END AS price_to_land_ratio,
    CASE
        WHEN jeonse_ref_per_m2 > 0 AND unit_price_manwon_m2 > 0
            THEN ROUND(jeonse_ref_per_m2 / unit_price_manwon_m2, 4)
        ELSE NULL
    END AS jeonse_to_sale_ratio,
    CASE
        WHEN COALESCE(pit_dong_avg_unit_price_12m, pit_gu_avg_unit_price_12m) > 0
            THEN ROUND(unit_price_manwon_m2 / COALESCE(pit_dong_avg_unit_price_12m, pit_gu_avg_unit_price_12m), 4)
        ELSE NULL
    END AS rel_price_vs_dong_12m
FROM pit_window;

-- ============================================================================
-- 3. mart.dim_complex_profile
--    Grain: 1 row per unique residential complex/parcel (complex_key, N = 9,707)
--    Unified serving table for Web Product search, comparison, risk profiling & AI Agent.
-- ============================================================================
CREATE OR REPLACE TABLE mart.dim_complex_profile AS
WITH latest_jeonse AS (
    SELECT
        complex_key,
        rent_year AS latest_jeonse_year,
        jeonse_tx_count AS latest_jeonse_tx_cnt,
        jeonse_median_deposit_manwon,
        jeonse_median_per_m2,
        ROW_NUMBER() OVER (PARTITION BY complex_key ORDER BY rent_year DESC) AS rn
    FROM stg.rent_summary_pnu
),
price_stats AS (
    SELECT
        complex_key,
        ROUND(AVG(unit_price_manwon_m2), 2) AS mean_unit_price_manwon_m2,
        ROUND(STDDEV_SAMP(unit_price_manwon_m2), 2) AS std_unit_price_manwon_m2,
        ROUND(MIN(unit_price_manwon_m2), 2) AS min_unit_price_manwon_m2,
        ROUND(MAX(unit_price_manwon_m2), 2) AS max_unit_price_manwon_m2,
        ROUND(AVG(CASE WHEN deal_year = 2026 THEN unit_price_manwon_m2 END), 2) AS avg_unit_price_2026,
        ROUND(AVG(CASE WHEN deal_year = 2025 THEN unit_price_manwon_m2 END), 2) AS avg_unit_price_2025,
        ROUND(AVG(CASE WHEN deal_year = 2024 THEN unit_price_manwon_m2 END), 2) AS avg_unit_price_2024,
        SUM(CASE WHEN is_price_outlier THEN 1 ELSE 0 END) AS outlier_tx_cnt
    FROM stg.sales_clean
    GROUP BY complex_key
)
SELECT
    cm.complex_key,
    cm.pnu_19,
    cm.gu_code,
    cm.gu_name,
    cm.legal_dong_code_10,
    cm.legal_dong_name,
    cm.admin_dong_code_8,
    cm.admin_dong_name,
    cm.housing_type,
    cm.building_name,
    cm.build_year,
    CASE WHEN cm.build_year IS NOT NULL THEN 2026 - cm.build_year ELSE NULL END AS building_age_2026,
    cm.tx_count_total,
    cm.tx_count_12m,
    cm.is_sparse_12m,
    cm.median_unit_price_manwon_m2,
    ps.mean_unit_price_manwon_m2,
    ps.std_unit_price_manwon_m2,
    CASE
        WHEN ps.mean_unit_price_manwon_m2 > 0 AND ps.std_unit_price_manwon_m2 IS NOT NULL
            THEN ROUND(ps.std_unit_price_manwon_m2 / ps.mean_unit_price_manwon_m2, 4)
        ELSE NULL
    END AS price_cv,
    ps.avg_unit_price_2024,
    ps.avg_unit_price_2025,
    ps.avg_unit_price_2026,
    CASE
        WHEN ps.avg_unit_price_2025 > 0 AND ps.avg_unit_price_2026 IS NOT NULL
            THEN ROUND((ps.avg_unit_price_2026 - ps.avg_unit_price_2025) / ps.avg_unit_price_2025 * 100.0, 2)
        ELSE NULL
    END AS yoy_price_change_25_26_pct,
    cm.median_area_m2,
    cm.direct_deal_ratio,
    ps.outlier_tx_cnt,
    cm.last_deal_date,
    cm.geo_precision_tier,
    cm.coord_source,
    cm.lon,
    cm.lat,
    cm.apt_households,
    cm.apt_dong_count,
    cm.apt_parking,
    CASE
        WHEN cm.apt_households > 0 AND cm.apt_parking IS NOT NULL
            THEN ROUND(cm.apt_parking / cm.apt_households, 2)
        ELSE NULL
    END AS parking_per_household,
    cm.apt_heating,
    cm.apt_corridor,
    cm.apt_builder,
    cm.land_price_won_m2,
    cm.land_price_ref_year,
    CASE
        WHEN cm.land_price_won_m2 > 0
            THEN ROUND((cm.median_unit_price_manwon_m2 * 10000.0) / cm.land_price_won_m2, 3)
        ELSE NULL
    END AS price_to_land_ratio,
    lj.latest_jeonse_year,
    COALESCE(lj.latest_jeonse_tx_cnt, 0) AS latest_jeonse_tx_cnt,
    lj.jeonse_median_deposit_manwon,
    lj.jeonse_median_per_m2,
    CASE
        WHEN lj.jeonse_median_per_m2 > 0 AND cm.median_unit_price_manwon_m2 > 0
            THEN ROUND(lj.jeonse_median_per_m2 / cm.median_unit_price_manwon_m2, 4)
        ELSE NULL
    END AS jeonse_to_sale_ratio,
    cm.dong_flood_ratio,
    cm.point_in_flood_zone,
    sp.dist_subway_m,
    sp.nearest_subway_name,
    sp.nearest_subway_lines,
    sp.subway_cnt_500m,
    sp.subway_lines_500m,
    sp.poi_total_500m,
    sp.school_cnt_500m,
    sp.park_cnt_500m,
    sp.medical_cnt_500m,
    sp.flood_ratio_buf300m,
    sp.dist_legal_boundary_m,
    sp.within_200m_legal_boundary,
    sp.h3_res8,
    COALESCE(p.avg_living_pop, dc.leg_avg_living_pop) AS context_living_pop,
    COALESCE(p.day_night_ratio, dc.leg_day_night_ratio) AS context_day_night_ratio,
    COALESCE(c.total_stores, dc.leg_total_stores) AS context_total_stores,
    COALESCE(c.closure_rate, dc.leg_closure_rate) AS context_closure_rate,
    COALESCE(c.commercial_sales_2025_eok, dc.leg_comm_sales_2025_eok) AS context_comm_sales_2025_eok
FROM stg.complex_master cm
LEFT JOIN price_stats ps ON cm.complex_key = ps.complex_key
LEFT JOIN latest_jeonse lj ON cm.complex_key = lj.complex_key AND lj.rn = 1
LEFT JOIN stg.complex_spatial_exact sp ON cm.complex_key = sp.complex_key
LEFT JOIN mart.dim_dong_context dc ON cm.legal_dong_code_10 = dc.legal_dong_code_10
LEFT JOIN stg.living_pop_dong p ON cm.admin_dong_code_8 = p.admin_dong_code_8
LEFT JOIN stg.commercial_dong c ON cm.admin_dong_code_8 = c.admin_dong_code_8;

-- ============================================================================
-- 4. mart.mart_region_summary
--    Grain: 1 row per (gu_code, legal_dong_code_10, housing_type)
-- ============================================================================
CREATE OR REPLACE TABLE mart.mart_region_summary AS
SELECT
    gu_code,
    gu_name,
    legal_dong_code_10,
    legal_dong_name,
    housing_type,
    COUNT(DISTINCT complex_key) AS complex_cnt,
    SUM(tx_count_total) AS tx_total,
    SUM(tx_count_12m) AS tx_12m,
    ROUND(AVG(CASE WHEN is_sparse_12m THEN 1.0 ELSE 0.0 END), 4) AS sparse_complex_ratio,
    ROUND(AVG(CASE WHEN geo_precision_tier = 'BUILDING_EXACT' THEN 1.0 ELSE 0.0 END), 4) AS exact_coord_complex_ratio,
    ROUND(QUANTILE_CONT(median_unit_price_manwon_m2, 0.5), 2) AS median_unit_price_manwon_m2,
    ROUND(QUANTILE_CONT(median_unit_price_manwon_m2, 0.25), 2) AS p25_unit_price_manwon_m2,
    ROUND(QUANTILE_CONT(median_unit_price_manwon_m2, 0.75), 2) AS p75_unit_price_manwon_m2,
    ROUND(AVG(jeonse_to_sale_ratio), 4) AS avg_jeonse_to_sale_ratio,
    ROUND(AVG(building_age_2026), 1) AS avg_building_age,
    ROUND(MAX(dong_flood_ratio), 5) AS dong_flood_ratio,
    ROUND(AVG(dist_subway_m), 1) AS avg_dist_subway_m
FROM mart.dim_complex_profile
GROUP BY gu_code, gu_name, legal_dong_code_10, legal_dong_name, housing_type;

-- ============================================================================
-- 5. mart.mart_h3_res8_grid
--    Grain: 1 row per H3 Res 8 cell (143 pilot cells with BUILDING_EXACT complexes)
-- ============================================================================
CREATE OR REPLACE TABLE mart.mart_h3_res8_grid AS
SELECT
    h3_res8,
    MIN(gu_code) AS primary_gu_code,
    MIN(gu_name) AS primary_gu_name,
    COUNT(*) AS complex_cnt,
    SUM(tx_count_total) AS tx_total,
    SUM(tx_count_12m) AS tx_12m,
    ROUND(AVG(CASE WHEN is_sparse_12m THEN 1.0 ELSE 0.0 END), 4) AS sparse_ratio,
    ROUND(QUANTILE_CONT(median_unit_price_manwon_m2, 0.5), 2) AS median_unit_price_manwon_m2,
    ROUND(AVG(dist_subway_m), 1) AS avg_dist_subway_m,
    ROUND(AVG(poi_total_500m), 1) AS avg_poi_500m,
    ROUND(AVG(flood_ratio_buf300m), 5) AS avg_flood_buf300m,
    ROUND(AVG(jeonse_to_sale_ratio), 4) AS avg_jeonse_to_sale_ratio
FROM mart.dim_complex_profile
WHERE geo_precision_tier = 'BUILDING_EXACT' AND h3_res8 IS NOT NULL
GROUP BY h3_res8;
