"""Run recent or historical USGS earthquake ETL and load it into PostgreSQL."""

from __future__ import annotations

import argparse
import os
from getpass import getpass

import pandas as pd
from dotenv import load_dotenv

from earthquake_etl import (
    DEPTH_CATEGORIES,
    MAGNITUDE_CATEGORIES,
    add_common_arguments,
    run_pipeline,
)

EVENT_UPSERT_SQL = """
INSERT INTO earthquake_events (
    event_id, magnitude, magnitude_type, place, event_title,
    event_time_utc, updated_time_utc, longitude, latitude, depth_km,
    felt_count, cdi, mmi, alert_level, significance, tsunami,
    event_status, event_url, event_type_code, magnitude_category_code,
    depth_category_code, network_code, event_code, associated_event_ids,
    source_codes, product_types, station_count, azimuthal_gap,
    nearest_station_distance_deg, rms_residual, magnitude_error,
    magnitude_station_count, horizontal_error_km, depth_error_km
)
VALUES %s
ON CONFLICT (event_id) DO UPDATE SET
    magnitude = EXCLUDED.magnitude,
    magnitude_type = EXCLUDED.magnitude_type,
    place = EXCLUDED.place,
    event_title = EXCLUDED.event_title,
    event_time_utc = EXCLUDED.event_time_utc,
    updated_time_utc = EXCLUDED.updated_time_utc,
    longitude = EXCLUDED.longitude,
    latitude = EXCLUDED.latitude,
    depth_km = EXCLUDED.depth_km,
    felt_count = EXCLUDED.felt_count,
    cdi = EXCLUDED.cdi,
    mmi = EXCLUDED.mmi,
    alert_level = EXCLUDED.alert_level,
    significance = EXCLUDED.significance,
    tsunami = EXCLUDED.tsunami,
    event_status = EXCLUDED.event_status,
    event_url = EXCLUDED.event_url,
    event_type_code = EXCLUDED.event_type_code,
    magnitude_category_code = EXCLUDED.magnitude_category_code,
    depth_category_code = EXCLUDED.depth_category_code,
    network_code = EXCLUDED.network_code,
    event_code = EXCLUDED.event_code,
    associated_event_ids = EXCLUDED.associated_event_ids,
    source_codes = EXCLUDED.source_codes,
    product_types = EXCLUDED.product_types,
    station_count = EXCLUDED.station_count,
    azimuthal_gap = EXCLUDED.azimuthal_gap,
    nearest_station_distance_deg = EXCLUDED.nearest_station_distance_deg,
    rms_residual = EXCLUDED.rms_residual,
    magnitude_error = EXCLUDED.magnitude_error,
    magnitude_station_count = EXCLUDED.magnitude_station_count,
    horizontal_error_km = EXCLUDED.horizontal_error_km,
    depth_error_km = EXCLUDED.depth_error_km,
    ingested_at = CURRENT_TIMESTAMP;
"""


def database_config() -> dict[str, str | int]:
    load_dotenv()
    password = os.getenv("DB_PASSWORD", "").strip() or getpass("PostgreSQL password: ")
    return {
        "host": os.getenv("DB_HOST", "localhost"),
        "port": int(os.getenv("DB_PORT", "5432")),
        "dbname": os.getenv("DB_NAME", "earthquake_db"),
        "user": os.getenv("DB_USER", "postgres"),
        "password": password,
    }


def db_value(value):
    """Convert pandas/numpy missing values and scalars to DB-friendly values."""
    if value is None or pd.isna(value):
        return None
    if isinstance(value, pd.Timestamp):
        return value.to_pydatetime()
    if hasattr(value, "item"):
        return value.item()
    return value


def build_event_record(row) -> tuple:
    """Build one fact-table insert row in the same order as EVENT_UPSERT_SQL.

    event_type_name is deliberately stored in the event_types lookup table,
    so only event_type_code is included in the fact-table record.
    """
    values = (
        row.event_id, row.magnitude, row.magnitude_type, row.place, row.event_title,
        row.event_time_utc, row.updated_time_utc, row.longitude, row.latitude, row.depth_km,
        row.felt_count, row.cdi, row.mmi, row.alert_level, row.significance, row.tsunami,
        row.event_status, row.event_url, row.event_type_code, row.magnitude_category_code,
        row.depth_category_code, row.network_code, row.event_code, row.associated_event_ids,
        row.source_codes, row.product_types, row.station_count, row.azimuthal_gap,
        row.nearest_station_distance_deg, row.rms_residual, row.magnitude_error,
        row.magnitude_station_count, row.horizontal_error_km, row.depth_error_km,
    )
    return tuple(db_value(value) for value in values)


def load_to_postgres(dataframe: pd.DataFrame) -> int:
    try:
        import psycopg2
        from psycopg2.extras import execute_values
    except ImportError as exc:
        raise RuntimeError(
            "PostgreSQL driver is not installed. Activate the virtual environment and run: "
            "python -m pip install -r requirements.txt"
        ) from exc

    if dataframe.empty:
        print("No clean records to load. PostgreSQL was not changed.")
        return 0

    config = database_config()
    connection = None
    try:
        connection = psycopg2.connect(**config)
        with connection:
            with connection.cursor() as cursor:
                magnitude_rows = [
                    (item["code"], item["label"], item["min"], item["max"], item["rank"])
                    for item in MAGNITUDE_CATEGORIES
                ]
                execute_values(
                    cursor,
                    """INSERT INTO magnitude_categories
                    (category_code, category_label, min_magnitude, max_magnitude, priority_rank)
                    VALUES %s
                    ON CONFLICT (category_code) DO UPDATE SET
                        category_label = EXCLUDED.category_label,
                        min_magnitude = EXCLUDED.min_magnitude,
                        max_magnitude = EXCLUDED.max_magnitude,
                        priority_rank = EXCLUDED.priority_rank""",
                    magnitude_rows,
                )

                depth_rows = [
                    (item["code"], item["label"], item["min"], item["max"], item["rank"])
                    for item in DEPTH_CATEGORIES
                ]
                execute_values(
                    cursor,
                    """INSERT INTO depth_categories
                    (depth_category_code, depth_category_label, min_depth_km, max_depth_km, priority_rank)
                    VALUES %s
                    ON CONFLICT (depth_category_code) DO UPDATE SET
                        depth_category_label = EXCLUDED.depth_category_label,
                        min_depth_km = EXCLUDED.min_depth_km,
                        max_depth_km = EXCLUDED.max_depth_km,
                        priority_rank = EXCLUDED.priority_rank""",
                    depth_rows,
                )

                event_type_rows = sorted({
                    (row.event_type_code, row.event_type_name)
                    for row in dataframe.itertuples(index=False)
                })
                execute_values(
                    cursor,
                    """INSERT INTO event_types (event_type_code, event_type_name)
                    VALUES %s
                    ON CONFLICT (event_type_code) DO UPDATE SET
                        event_type_name = EXCLUDED.event_type_name""",
                    event_type_rows,
                )

                records = [build_event_record(row) for row in dataframe.itertuples(index=False)]

                execute_values(cursor, EVENT_UPSERT_SQL, records, page_size=500)

        print(f"Loaded or updated {len(dataframe)} earthquake records in PostgreSQL.")
        return len(dataframe)
    except psycopg2.Error:
        if connection:
            connection.rollback()
        raise
    finally:
        if connection:
            connection.close()
            print("PostgreSQL connection closed.")


def main() -> None:
    parser = argparse.ArgumentParser(description="Extract USGS earthquake data and load it into PostgreSQL.")
    add_common_arguments(parser)
    args = parser.parse_args()

    dataframe, stats = run_pipeline(
        period=args.period,
        output_dir=args.output_dir,
        start_date=args.start_date,
        end_date=args.end_date,
        min_magnitude=args.min_magnitude,
        max_magnitude=args.max_magnitude,
    )
    loaded = load_to_postgres(dataframe)
    print("\nPipeline summary")
    print(f"Accepted records: {stats['accepted']}")
    print(f"Loaded records  : {loaded}")
    print("The database can now be analysed using earthquake_db.sql in pgAdmin 4.")


if __name__ == "__main__":
    main()
