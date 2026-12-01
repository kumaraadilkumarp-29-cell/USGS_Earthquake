/*
USGS EARTHQUAKE ETL PROJECT - PostgreSQL setup and business queries

SETUP
1. Create a PostgreSQL database named earthquake_db in pgAdmin 4.
2. Open Query Tool for earthquake_db.
3. Execute this complete file. Lookup data is inserted automatically.
4. Run earthquake_postgres.py to load recent or historical API records.

The main event table stores a broad set of catalog attributes. Optional USGS
fields remain NULL when the source does not report them; values are not invented.
*/

CREATE TABLE IF NOT EXISTS magnitude_categories (
    category_code VARCHAR(15) PRIMARY KEY,
    category_label VARCHAR(30) NOT NULL,
    min_magnitude NUMERIC(4,2),
    max_magnitude NUMERIC(4,2),
    priority_rank SMALLINT NOT NULL
);

CREATE TABLE IF NOT EXISTS depth_categories (
    depth_category_code VARCHAR(15) PRIMARY KEY,
    depth_category_label VARCHAR(40) NOT NULL,
    min_depth_km NUMERIC(8,3),
    max_depth_km NUMERIC(8,3),
    priority_rank SMALLINT NOT NULL
);

CREATE TABLE IF NOT EXISTS event_types (
    event_type_code VARCHAR(40) PRIMARY KEY,
    event_type_name VARCHAR(80) NOT NULL
);

CREATE TABLE IF NOT EXISTS earthquake_events (
    event_id VARCHAR(40) PRIMARY KEY,
    magnitude NUMERIC(4,2),
    magnitude_type VARCHAR(12),
    place TEXT NOT NULL,
    event_title TEXT,
    event_time_utc TIMESTAMPTZ NOT NULL,
    updated_time_utc TIMESTAMPTZ,
    longitude NUMERIC(10,6),
    latitude NUMERIC(9,6),
    depth_km NUMERIC(8,3),
    felt_count INTEGER,
    cdi NUMERIC(5,2),
    mmi NUMERIC(5,2),
    alert_level VARCHAR(10),
    significance INTEGER,
    tsunami BOOLEAN NOT NULL DEFAULT FALSE,
    event_status VARCHAR(30),
    event_url TEXT,
    event_type_code VARCHAR(40) REFERENCES event_types(event_type_code),
    magnitude_category_code VARCHAR(15) REFERENCES magnitude_categories(category_code),
    depth_category_code VARCHAR(15) REFERENCES depth_categories(depth_category_code),
    network_code VARCHAR(12),
    event_code VARCHAR(40),
    associated_event_ids TEXT,
    source_codes TEXT,
    product_types TEXT,
    station_count INTEGER,
    azimuthal_gap NUMERIC(7,3),
    nearest_station_distance_deg NUMERIC(9,4),
    rms_residual NUMERIC(9,4),
    magnitude_error NUMERIC(9,4),
    magnitude_station_count INTEGER,
    horizontal_error_km NUMERIC(10,4),
    depth_error_km NUMERIC(10,4),
    ingested_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
    CONSTRAINT chk_latitude CHECK (latitude IS NULL OR latitude BETWEEN -90 AND 90),
    CONSTRAINT chk_longitude CHECK (longitude IS NULL OR longitude BETWEEN -180 AND 180),
    CONSTRAINT chk_depth CHECK (depth_km IS NULL OR depth_km BETWEEN -100 AND 1000),
    CONSTRAINT chk_magnitude CHECK (magnitude IS NULL OR magnitude BETWEEN -2 AND 10),
    CONSTRAINT chk_felt CHECK (felt_count IS NULL OR felt_count >= 0),
    CONSTRAINT chk_station_count CHECK (station_count IS NULL OR station_count >= 0),
    CONSTRAINT chk_magnitude_station_count CHECK (magnitude_station_count IS NULL OR magnitude_station_count >= 0),
    CONSTRAINT chk_azimuthal_gap CHECK (azimuthal_gap IS NULL OR azimuthal_gap BETWEEN 0 AND 360),
    CONSTRAINT chk_alert CHECK (alert_level IS NULL OR alert_level IN ('green', 'yellow', 'orange', 'red'))
);

/* Upgrade an earlier version of this student project without deleting data. */
ALTER TABLE earthquake_events ADD COLUMN IF NOT EXISTS event_title TEXT;
ALTER TABLE earthquake_events ADD COLUMN IF NOT EXISTS depth_category_code VARCHAR(15);
ALTER TABLE earthquake_events ADD COLUMN IF NOT EXISTS network_code VARCHAR(12);
ALTER TABLE earthquake_events ADD COLUMN IF NOT EXISTS event_code VARCHAR(40);
ALTER TABLE earthquake_events ADD COLUMN IF NOT EXISTS associated_event_ids TEXT;
ALTER TABLE earthquake_events ADD COLUMN IF NOT EXISTS source_codes TEXT;
ALTER TABLE earthquake_events ADD COLUMN IF NOT EXISTS product_types TEXT;
ALTER TABLE earthquake_events ADD COLUMN IF NOT EXISTS station_count INTEGER;
ALTER TABLE earthquake_events ADD COLUMN IF NOT EXISTS azimuthal_gap NUMERIC(7,3);
ALTER TABLE earthquake_events ADD COLUMN IF NOT EXISTS nearest_station_distance_deg NUMERIC(9,4);
ALTER TABLE earthquake_events ADD COLUMN IF NOT EXISTS rms_residual NUMERIC(9,4);
ALTER TABLE earthquake_events ADD COLUMN IF NOT EXISTS magnitude_error NUMERIC(9,4);
ALTER TABLE earthquake_events ADD COLUMN IF NOT EXISTS magnitude_station_count INTEGER;
ALTER TABLE earthquake_events ADD COLUMN IF NOT EXISTS horizontal_error_km NUMERIC(10,4);
ALTER TABLE earthquake_events ADD COLUMN IF NOT EXISTS depth_error_km NUMERIC(10,4);

DO $$
BEGIN
    IF NOT EXISTS (
        SELECT 1 FROM pg_constraint
        WHERE conrelid = 'earthquake_events'::regclass
          AND confrelid = 'depth_categories'::regclass
          AND contype = 'f'
    ) THEN
        ALTER TABLE earthquake_events
        ADD CONSTRAINT fk_earthquake_depth_category
        FOREIGN KEY (depth_category_code)
        REFERENCES depth_categories(depth_category_code);
    END IF;
END $$;

CREATE INDEX IF NOT EXISTS idx_earthquake_time ON earthquake_events(event_time_utc);
CREATE INDEX IF NOT EXISTS idx_earthquake_place ON earthquake_events(place);
CREATE INDEX IF NOT EXISTS idx_earthquake_magnitude ON earthquake_events(magnitude);
CREATE INDEX IF NOT EXISTS idx_earthquake_category ON earthquake_events(magnitude_category_code);
CREATE INDEX IF NOT EXISTS idx_earthquake_depth_category ON earthquake_events(depth_category_code);
CREATE INDEX IF NOT EXISTS idx_earthquake_network ON earthquake_events(network_code);
CREATE INDEX IF NOT EXISTS idx_earthquake_alert ON earthquake_events(alert_level);

INSERT INTO magnitude_categories
(category_code, category_label, min_magnitude, max_magnitude, priority_rank)
VALUES
('MICRO', 'Micro', NULL, 1.99, 1),
('MINOR', 'Minor', 2.00, 3.99, 2),
('LIGHT', 'Light', 4.00, 4.99, 3),
('MODERATE', 'Moderate', 5.00, 5.99, 4),
('STRONG', 'Strong', 6.00, 6.99, 5),
('MAJOR', 'Major', 7.00, 7.99, 6),
('GREAT', 'Great', 8.00, NULL, 7),
('UNKNOWN', 'Unknown', NULL, NULL, 0)
ON CONFLICT (category_code) DO NOTHING;

INSERT INTO depth_categories
(depth_category_code, depth_category_label, min_depth_km, max_depth_km, priority_rank)
VALUES
('SHALLOW', 'Shallow (<70 km)', NULL, 69.999, 1),
('INTERMEDIATE', 'Intermediate (70-300 km)', 70.000, 299.999, 2),
('DEEP', 'Deep (>=300 km)', 300.000, NULL, 3),
('UNKNOWN', 'Unknown', NULL, NULL, 0)
ON CONFLICT (depth_category_code) DO NOTHING;

INSERT INTO event_types (event_type_code, event_type_name)
VALUES ('earthquake', 'Earthquake'), ('unknown', 'Unknown')
ON CONFLICT (event_type_code) DO NOTHING;

/* ------------------------------------------------------------
   BUSINESS QUERIES - 25 examples using the loaded historical data
   ------------------------------------------------------------ */

-- Q1. Overall dataset size, average and strongest magnitudes, and date coverage.
SELECT COUNT(*) AS total_events,
       ROUND(AVG(magnitude), 2) AS average_magnitude,
       MAX(magnitude) AS strongest_magnitude,
       MIN(event_time_utc) AS first_event_utc,
       MAX(event_time_utc) AS latest_event_utc
FROM earthquake_events;

-- Q2. Event counts and average magnitudes by magnitude category (JOIN + GROUP BY).
SELECT mc.category_label, COUNT(ee.event_id) AS event_count,
       ROUND(AVG(ee.magnitude), 2) AS average_magnitude
FROM magnitude_categories mc
LEFT JOIN earthquake_events ee ON ee.magnitude_category_code = mc.category_code
GROUP BY mc.category_code, mc.category_label, mc.priority_rank
ORDER BY mc.priority_rank;

-- Q3. Place descriptions with the largest number of recorded events.
SELECT place, COUNT(*) AS event_count, ROUND(AVG(magnitude), 2) AS average_magnitude
FROM earthquake_events
GROUP BY place
ORDER BY event_count DESC, average_magnitude DESC
LIMIT 15;

-- Q4. Daily event trend in UTC.
SELECT (event_time_utc AT TIME ZONE 'UTC')::date AS event_day_utc,
       COUNT(*) AS event_count, ROUND(AVG(magnitude), 2) AS average_magnitude
FROM earthquake_events
GROUP BY (event_time_utc AT TIME ZONE 'UTC')::date
ORDER BY event_day_utc;

-- Q5. Events by tsunami flag and reported alert level.
SELECT tsunami, COALESCE(alert_level, 'not reported') AS alert_level,
       COUNT(*) AS event_count, MAX(magnitude) AS strongest_magnitude
FROM earthquake_events
GROUP BY tsunami, COALESCE(alert_level, 'not reported')
ORDER BY event_count DESC;

-- Q6. Event types in the dataset (JOIN + GROUP BY).
SELECT et.event_type_name, COUNT(ee.event_id) AS event_count,
       ROUND(AVG(ee.magnitude), 2) AS average_magnitude
FROM event_types et
LEFT JOIN earthquake_events ee ON ee.event_type_code = et.event_type_code
GROUP BY et.event_type_code, et.event_type_name
ORDER BY event_count DESC;

-- Q7. Rank the ten strongest earthquakes (ROW_NUMBER window function).
SELECT event_id, place, magnitude, event_time_utc,
       ROW_NUMBER() OVER (ORDER BY magnitude DESC NULLS LAST, event_time_utc DESC) AS strength_rank
FROM earthquake_events
ORDER BY strength_rank
LIMIT 10;

-- Q8. Strongest recorded event for each event type (CTE + JOIN + window function).
WITH ranked_events AS (
    SELECT ee.event_id, et.event_type_name, ee.place, ee.magnitude, ee.event_time_utc,
           ROW_NUMBER() OVER (PARTITION BY ee.event_type_code
                              ORDER BY ee.magnitude DESC NULLS LAST, ee.event_time_utc DESC) AS row_num
    FROM earthquake_events ee
    JOIN event_types et ON et.event_type_code = ee.event_type_code
)
SELECT event_type_name, event_id, place, magnitude, event_time_utc
FROM ranked_events WHERE row_num = 1
ORDER BY magnitude DESC NULLS LAST;

-- Q9. Monthly event totals and cumulative event count (CTE + SUM OVER).
WITH monthly_counts AS (
    SELECT DATE_TRUNC('month', event_time_utc AT TIME ZONE 'UTC')::date AS event_month,
           COUNT(*) AS event_count
    FROM earthquake_events
    GROUP BY DATE_TRUNC('month', event_time_utc AT TIME ZONE 'UTC')::date
)
SELECT event_month, event_count,
       SUM(event_count) OVER (ORDER BY event_month) AS cumulative_events
FROM monthly_counts ORDER BY event_month;

-- Q10. Seven-day moving average of daily event counts.
WITH date_bounds AS (
    SELECT MIN((event_time_utc AT TIME ZONE 'UTC')::date) AS first_day,
           MAX((event_time_utc AT TIME ZONE 'UTC')::date) AS last_day
    FROM earthquake_events
), calendar AS (
    SELECT generate_series(first_day, last_day, INTERVAL '1 day')::date AS event_day
    FROM date_bounds WHERE first_day IS NOT NULL
), daily_counts AS (
    SELECT c.event_day, COUNT(ee.event_id) AS event_count
    FROM calendar c LEFT JOIN earthquake_events ee
      ON (ee.event_time_utc AT TIME ZONE 'UTC')::date = c.event_day
    GROUP BY c.event_day
)
SELECT event_day, event_count,
       ROUND(AVG(event_count) OVER (ORDER BY event_day ROWS BETWEEN 6 PRECEDING AND CURRENT ROW), 2)
           AS seven_day_moving_average
FROM daily_counts ORDER BY event_day;

-- Q11. Events with the highest number of community felt reports.
SELECT event_id, place, magnitude, felt_count, cdi, event_time_utc
FROM earthquake_events WHERE felt_count IS NOT NULL
ORDER BY felt_count DESC LIMIT 15;

-- Q12. Counts, average depth and magnitude by depth category (JOIN + GROUP BY).
SELECT dc.depth_category_label, COUNT(ee.event_id) AS event_count,
       ROUND(AVG(ee.depth_km), 2) AS average_depth_km,
       ROUND(AVG(ee.magnitude), 2) AS average_magnitude
FROM depth_categories dc
LEFT JOIN earthquake_events ee ON ee.depth_category_code = dc.depth_category_code
GROUP BY dc.depth_category_code, dc.depth_category_label, dc.priority_rank
ORDER BY dc.priority_rank;

-- Q13. Data quality profile for important columns.
SELECT COUNT(*) AS total_records,
       COUNT(*) FILTER (WHERE magnitude IS NULL) AS missing_magnitude,
       COUNT(*) FILTER (WHERE latitude IS NULL OR longitude IS NULL) AS missing_coordinates,
       COUNT(*) FILTER (WHERE depth_km IS NULL) AS missing_depth,
       COUNT(*) FILTER (WHERE felt_count IS NULL) AS missing_felt_reports,
       COUNT(*) FILTER (WHERE network_code IS NULL) AS missing_network_code
FROM earthquake_events;

-- Q14. Verify event-ID uniqueness (the primary key should prevent duplicates).
SELECT event_id, COUNT(*) AS record_count
FROM earthquake_events GROUP BY event_id HAVING COUNT(*) > 1;

-- Q15. Which USGS reporting networks contributed the most events?
SELECT COALESCE(network_code, 'Unknown') AS network,
       COUNT(*) AS event_count, ROUND(AVG(magnitude), 2) AS average_magnitude,
       MAX(magnitude) AS strongest_magnitude
FROM earthquake_events
GROUP BY COALESCE(network_code, 'Unknown')
ORDER BY event_count DESC LIMIT 20;

-- Q16. Magnitude distribution by shallow, intermediate and deep events.
SELECT dc.depth_category_label, mc.category_label,
       COUNT(ee.event_id) AS event_count
FROM earthquake_events ee
JOIN depth_categories dc ON dc.depth_category_code = ee.depth_category_code
JOIN magnitude_categories mc ON mc.category_code = ee.magnitude_category_code
GROUP BY dc.depth_category_label, dc.priority_rank, mc.category_label, mc.priority_rank
ORDER BY dc.priority_rank, mc.priority_rank;

-- Q17. Strongest event in every calendar month (ROW_NUMBER partitioned by month).
WITH monthly_rank AS (
    SELECT event_id, place, magnitude,
           DATE_TRUNC('month', event_time_utc AT TIME ZONE 'UTC')::date AS event_month,
           ROW_NUMBER() OVER (
               PARTITION BY DATE_TRUNC('month', event_time_utc AT TIME ZONE 'UTC')
               ORDER BY magnitude DESC NULLS LAST
           ) AS month_rank
    FROM earthquake_events
)
SELECT event_month, event_id, place, magnitude
FROM monthly_rank WHERE month_rank = 1 ORDER BY event_month;

-- Q18. Event counts by azimuthal-gap quality band. Smaller gaps generally mean better station coverage.
SELECT CASE
         WHEN azimuthal_gap IS NULL THEN 'Not reported'
         WHEN azimuthal_gap <= 90 THEN 'Good (0-90 degrees)'
         WHEN azimuthal_gap <= 180 THEN 'Fair (90-180 degrees)'
         ELSE 'Wide (>180 degrees)'
       END AS gap_quality,
       COUNT(*) AS event_count, ROUND(AVG(magnitude), 2) AS average_magnitude
FROM earthquake_events
GROUP BY gap_quality
ORDER BY event_count DESC;

-- Q19. Is magnitude associated with the number of felt reports? (Pearson correlation).
SELECT COUNT(*) AS usable_event_count,
       ROUND(CORR(magnitude, felt_count)::numeric, 3) AS magnitude_felt_correlation
FROM earthquake_events
WHERE magnitude IS NOT NULL AND felt_count IS NOT NULL;

-- Q20. Compare event types across USGS networks (JOIN + GROUP BY).
SELECT COALESCE(ee.network_code, 'Unknown') AS network,
       et.event_type_name, COUNT(*) AS event_count
FROM earthquake_events ee
JOIN event_types et ON et.event_type_code = ee.event_type_code
GROUP BY COALESCE(ee.network_code, 'Unknown'), et.event_type_name
ORDER BY event_count DESC LIMIT 30;

-- Q21. Which events have the largest number of reporting stations?
SELECT event_id, place, magnitude, station_count, azimuthal_gap, event_time_utc
FROM earthquake_events WHERE station_count IS NOT NULL
ORDER BY station_count DESC LIMIT 15;

-- Q22. Compare the reported magnitude/depth uncertainty by magnitude category.
SELECT mc.category_label, COUNT(*) AS event_count,
       ROUND(AVG(ee.magnitude_error), 3) AS avg_magnitude_error,
       ROUND(AVG(ee.depth_error_km), 3) AS avg_depth_error_km,
       ROUND(AVG(ee.horizontal_error_km), 3) AS avg_horizontal_error_km
FROM earthquake_events ee
JOIN magnitude_categories mc ON mc.category_code = ee.magnitude_category_code
GROUP BY mc.category_label, mc.priority_rank
ORDER BY mc.priority_rank;

-- Q23. List stronger events that have no alert-level value reported.
SELECT event_id, place, magnitude, significance, event_time_utc
FROM earthquake_events
WHERE magnitude >= 5 AND alert_level IS NULL
ORDER BY magnitude DESC, event_time_utc DESC
LIMIT 30;

-- Q24. Count strong-or-greater events by year.
SELECT EXTRACT(YEAR FROM event_time_utc AT TIME ZONE 'UTC')::int AS event_year,
       COUNT(*) AS strong_event_count,
       MAX(magnitude) AS strongest_event
FROM earthquake_events
WHERE magnitude >= 6
GROUP BY EXTRACT(YEAR FROM event_time_utc AT TIME ZONE 'UTC')
ORDER BY event_year;

-- Q25. Compare average reported depth and significance by event status.
SELECT COALESCE(event_status, 'Unknown') AS status,
       COUNT(*) AS event_count,
       ROUND(AVG(depth_km), 2) AS average_depth_km,
       ROUND(AVG(significance), 1) AS average_significance
FROM earthquake_events
GROUP BY COALESCE(event_status, 'Unknown')
ORDER BY event_count DESC;

/* Optional: remove only loaded event facts; lookup tables are retained.
TRUNCATE TABLE earthquake_events;
*/
