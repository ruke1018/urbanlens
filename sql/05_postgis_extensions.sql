-- UrbanLens PostgreSQL 16 + PostGIS 3.4 Spatial Extension & GIST Indexing Script
-- Execute after sql/01_staging_schema.sql when deploying to PostgreSQL/PostGIS via docker-compose.

CREATE EXTENSION IF NOT EXISTS postgis;

-- Add native PostGIS WGS84 Point & Korea Metric (EPSG:5179) geometry columns
ALTER TABLE stg.complex_master
    ADD COLUMN IF NOT EXISTS geom_4326 GEOMETRY(Point, 4326),
    ADD COLUMN IF NOT EXISTS geom_5179 GEOMETRY(Point, 5179);

UPDATE stg.complex_master
SET
    geom_4326 = ST_SetSRID(ST_MakePoint(lon, lat), 4326),
    geom_5179 = ST_Transform(ST_SetSRID(ST_MakePoint(lon, lat), 4326), 5179)
WHERE geo_precision_tier = 'BUILDING_EXACT' AND lon IS NOT NULL AND lat IS NOT NULL;

ALTER TABLE stg.subway_stations
    ADD COLUMN IF NOT EXISTS geom_5179 GEOMETRY(Point, 5179);

UPDATE stg.subway_stations
SET geom_5179 = ST_Transform(ST_SetSRID(ST_MakePoint(lon, lat), 4326), 5179)
WHERE lon IS NOT NULL AND lat IS NOT NULL;

-- Spatial GIST Indexes for sub-millisecond ST_DWithin / ST_Intersects queries
CREATE INDEX IF NOT EXISTS idx_complex_geom_5179 ON stg.complex_master USING GIST (geom_5179);
CREATE INDEX IF NOT EXISTS idx_subway_geom_5179 ON stg.subway_stations USING GIST (geom_5179);

-- Example Production PostGIS Query: Nearest Subway & 500m Walking Buffer Line Count
CREATE OR REPLACE VIEW stg.v_postgis_transit_500m AS
SELECT
    c.complex_key,
    c.building_name,
    COUNT(s.station_name) AS subway_cnt_500m,
    COALESCE(SUM(s.line_count), 0) AS subway_lines_500m,
    ROUND(MIN(ST_Distance(c.geom_5179, s.geom_5179))::numeric, 1) AS min_subway_dist_m
FROM stg.complex_master c
LEFT JOIN stg.subway_stations s
    ON ST_DWithin(c.geom_5179, s.geom_5179, 500.0)
WHERE c.geom_5179 IS NOT NULL
GROUP BY c.complex_key, c.building_name;
