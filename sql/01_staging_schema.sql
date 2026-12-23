-- UrbanLens Staging Schema DDL (PostgreSQL 16 + PostGIS 3.4 / DuckDB Compatible)
-- Generated in PHASE 3 (Data Quality)

CREATE SCHEMA IF NOT EXISTS stg;

CREATE TABLE IF NOT EXISTS stg.pilot_districts (
    gu_code VARCHAR(5) PRIMARY KEY,
    gu_name VARCHAR(30) NOT NULL
);

CREATE TABLE IF NOT EXISTS stg.legal_to_admin_dong_map (
    gu_code VARCHAR(5) NOT NULL,
    legal_dong_code_10 VARCHAR(10) NOT NULL,
    legal_dong_name VARCHAR(50) NOT NULL,
    admin_dong_code_8 VARCHAR(8) NOT NULL,
    admin_dong_name VARCHAR(60) NOT NULL,
    overlap_area_m2 DOUBLE PRECISION NOT NULL,
    area_weight_norm DOUBLE PRECISION NOT NULL,
    PRIMARY KEY (legal_dong_code_10, admin_dong_code_8)
);

CREATE TABLE IF NOT EXISTS stg.subway_stations (
    station_id VARCHAR(20),
    station_name VARCHAR(80) PRIMARY KEY,
    lines VARCHAR(200),
    line_count INTEGER NOT NULL,
    lat DOUBLE PRECISION NOT NULL,
    lon DOUBLE PRECISION NOT NULL
);

CREATE TABLE IF NOT EXISTS stg.commercial_dong (
    admin_dong_code_8 VARCHAR(8) PRIMARY KEY,
    admin_dong_name VARCHAR(60),
    ref_quarter VARCHAR(10),
    total_stores INTEGER,
    franchise_stores INTEGER,
    open_stores INTEGER,
    close_stores INTEGER,
    closure_rate DOUBLE PRECISION,
    franchise_ratio DOUBLE PRECISION,
    commercial_sales_2025_eok DOUBLE PRECISION
);

CREATE TABLE IF NOT EXISTS stg.living_pop_dong (
    admin_dong_code_8 VARCHAR(8) PRIMARY KEY,
    avg_living_pop DOUBLE PRECISION,
    day_living_pop DOUBLE PRECISION,
    night_living_pop DOUBLE PRECISION,
    day_night_ratio DOUBLE PRECISION,
    ref_month VARCHAR(6)
);

CREATE TABLE IF NOT EXISTS stg.complex_master (
    complex_key VARCHAR(30) PRIMARY KEY,
    pnu_19 VARCHAR(19) NOT NULL,
    gu_code VARCHAR(5) NOT NULL,
    gu_name VARCHAR(30) NOT NULL,
    legal_dong_code_10 VARCHAR(10) NOT NULL,
    legal_dong_name VARCHAR(50) NOT NULL,
    admin_dong_code_8 VARCHAR(8),
    admin_dong_name VARCHAR(60),
    housing_type VARCHAR(20) NOT NULL,
    building_name VARCHAR(120),
    build_year INTEGER,
    tx_count_total INTEGER NOT NULL,
    tx_count_12m INTEGER NOT NULL,
    is_sparse_12m BOOLEAN NOT NULL,
    median_unit_price_manwon_m2 DOUBLE PRECISION,
    median_area_m2 DOUBLE PRECISION,
    direct_deal_ratio DOUBLE PRECISION,
    last_deal_date DATE,
    geo_precision_tier VARCHAR(20) NOT NULL,
    coord_source VARCHAR(30) NOT NULL,
    lon DOUBLE PRECISION,
    lat DOUBLE PRECISION,
    apt_households DOUBLE PRECISION,
    apt_dong_count DOUBLE PRECISION,
    apt_parking DOUBLE PRECISION,
    land_price_won_m2 DOUBLE PRECISION,
    land_price_ref_year INTEGER,
    dong_flood_ratio DOUBLE PRECISION,
    point_in_flood_zone BOOLEAN NOT NULL
);

CREATE TABLE IF NOT EXISTS stg.sales_clean (
    deal_id VARCHAR(12) PRIMARY KEY,
    complex_key VARCHAR(30) NOT NULL REFERENCES stg.complex_master(complex_key),
    pnu_19 VARCHAR(19) NOT NULL,
    gu_code VARCHAR(5) NOT NULL,
    gu_name VARCHAR(30) NOT NULL,
    legal_dong_code_10 VARCHAR(10) NOT NULL,
    legal_dong_name VARCHAR(50) NOT NULL,
    admin_dong_code_8 VARCHAR(8),
    housing_type VARCHAR(20) NOT NULL,
    building_name VARCHAR(120),
    deal_date DATE NOT NULL,
    deal_year INTEGER NOT NULL,
    deal_ym VARCHAR(6) NOT NULL,
    price_manwon DOUBLE PRECISION NOT NULL,
    area_m2 DOUBLE PRECISION NOT NULL,
    unit_price_manwon_m2 DOUBLE PRECISION NOT NULL,
    floor INTEGER,
    build_year INTEGER,
    building_age INTEGER,
    deal_type VARCHAR(20),
    is_direct_deal BOOLEAN NOT NULL,
    is_price_outlier BOOLEAN NOT NULL,
    temporal_age_anomaly BOOLEAN NOT NULL,
    geo_precision_tier VARCHAR(20) NOT NULL,
    coord_source VARCHAR(30) NOT NULL,
    lon DOUBLE PRECISION,
    lat DOUBLE PRECISION,
    land_price_won_m2 DOUBLE PRECISION,
    land_price_ref_year INTEGER
);

CREATE TABLE IF NOT EXISTS stg.dq_audit_log (
    check_id VARCHAR(10) PRIMARY KEY,
    issue VARCHAR(80) NOT NULL,
    detection_rule TEXT NOT NULL,
    severity VARCHAR(12) NOT NULL,
    raw_count INTEGER NOT NULL,
    post_count INTEGER NOT NULL,
    treatment TEXT NOT NULL,
    validation VARCHAR(120) NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_sales_complex ON stg.sales_clean(complex_key);
CREATE INDEX IF NOT EXISTS idx_sales_deal_date ON stg.sales_clean(deal_date);
CREATE INDEX IF NOT EXISTS idx_sales_gu_type ON stg.sales_clean(gu_code, housing_type);
CREATE INDEX IF NOT EXISTS idx_complex_pnu ON stg.complex_master(pnu_19);
CREATE INDEX IF NOT EXISTS idx_complex_tier ON stg.complex_master(geo_precision_tier);
