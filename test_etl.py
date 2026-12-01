"""Offline tests for transformation, enrichment and date-window helpers."""

import unittest
from datetime import datetime, timezone

from earthquake_postgres import EVENT_UPSERT_SQL, build_event_record

from earthquake_etl import (
    EXPECTED_COLUMNS,
    depth_category,
    fetch_earthquakes,
    magnitude_category,
    month_windows,
    parse_input_datetime,
    transform_features,
)


def feature(event_id="test-1", magnitude=4.5, place="  12 km   east of Example  ", timestamp=1764547200000):
    return {
        "type": "Feature",
        "id": event_id,
        "properties": {
            "mag": magnitude,
            "place": place,
            "title": "M 4.5 - 12 km east of Example",
            "time": timestamp,
            "updated": timestamp,
            "magType": "ml",
            "type": "earthquake",
            "felt": 7,
            "alert": "YELLOW",
            "sig": 25,
            "tsunami": 0,
            "status": "reviewed",
            "url": "https://example.test/event",
            "net": "us",
            "code": "abcd1234",
            "ids": ",usabcd1234,",
            "sources": ",us,",
            "types": ",origin,phase-data,",
            "nst": 18,
            "gap": 72.5,
            "dmin": 0.22,
            "rms": 0.54,
            "magError": 0.11,
            "magNst": 12,
            "horizontalError": 1.4,
            "depthError": 2.1,
        },
        "geometry": {"type": "Point", "coordinates": [80.2, 13.1, 10.0]},
    }


class EarthquakeETLTests(unittest.TestCase):
    def test_magnitude_bands(self):
        self.assertEqual(magnitude_category(1.9), "MICRO")
        self.assertEqual(magnitude_category(2.0), "MINOR")
        self.assertEqual(magnitude_category(4.0), "LIGHT")
        self.assertEqual(magnitude_category(5.0), "MODERATE")
        self.assertEqual(magnitude_category(6.0), "STRONG")
        self.assertEqual(magnitude_category(7.0), "MAJOR")
        self.assertEqual(magnitude_category(8.0), "GREAT")
        self.assertEqual(magnitude_category(None), "UNKNOWN")

    def test_depth_bands(self):
        self.assertEqual(depth_category(12), "SHALLOW")
        self.assertEqual(depth_category(70), "INTERMEDIATE")
        self.assertEqual(depth_category(350), "DEEP")
        self.assertEqual(depth_category(None), "UNKNOWN")

    def test_text_and_alert_standardization(self):
        data, stats = transform_features([feature()])
        self.assertEqual(data.loc[0, "place"], "12 km east of Example")
        self.assertEqual(data.loc[0, "alert_level"], "yellow")
        self.assertEqual(stats["accepted"], 1)

    def test_geojson_coordinate_order(self):
        data, _ = transform_features([feature()])
        self.assertEqual(float(data.loc[0, "longitude"]), 80.2)
        self.assertEqual(float(data.loc[0, "latitude"]), 13.1)
        self.assertEqual(float(data.loc[0, "depth_km"]), 10.0)

    def test_extended_catalog_fields_are_kept(self):
        data, _ = transform_features([feature()])
        row = data.iloc[0]
        self.assertEqual(row["network_code"], "US")
        self.assertEqual(row["station_count"], 18)
        self.assertAlmostEqual(float(row["azimuthal_gap"]), 72.5)
        self.assertEqual(row["depth_category_code"], "SHALLOW")
        self.assertEqual(row["event_title"], "M 4.5 - 12 km east of Example")

    def test_postgres_fact_insert_matches_transformed_record_fields(self):
        import re
        data, _ = transform_features([feature()])
        record = build_event_record(next(data.itertuples(index=False)))
        self.assertEqual(len(record), len(EXPECTED_COLUMNS) - 1)  # event_type_name is normalized separately
        raw_columns = re.search(r"INSERT INTO earthquake_events \((.*?)\)\s*VALUES", EVENT_UPSERT_SQL, re.S).group(1)
        insert_columns = [column.strip() for column in raw_columns.split(",")]
        expected_columns = [column for column in EXPECTED_COLUMNS if column != "event_type_name"]
        self.assertEqual(insert_columns, expected_columns)

    def test_duplicate_id_removed(self):
        data, stats = transform_features([feature(), feature()])
        self.assertEqual(len(data), 1)
        self.assertEqual(stats["duplicates"], 1)

    def test_invalid_timestamp_rejected(self):
        data, stats = transform_features([feature(timestamp=None)])
        self.assertTrue(data.empty)
        self.assertEqual(stats["rejected"], 1)

    def test_invalid_magnitude_becomes_missing(self):
        data, _ = transform_features([feature(magnitude=99)])
        value = data.loc[0, "magnitude"]
        self.assertTrue(value is None or value != value)  # None or NaN
        self.assertEqual(data.loc[0, "magnitude_category_code"], "UNKNOWN")

    def test_date_parser_uses_utc(self):
        parsed = parse_input_datetime("2025-01-02")
        self.assertEqual(parsed, datetime(2025, 1, 2, tzinfo=timezone.utc))

    def test_magnitude_filters_require_historical_dates(self):
        with self.assertRaises(ValueError):
            fetch_earthquakes(min_magnitude=2.5)

    def test_month_windows_cover_range_without_gaps(self):
        start = parse_input_datetime("2025-01-30")
        end = parse_input_datetime("2025-03-02", is_end=True)
        windows = list(month_windows(start, end))
        self.assertEqual(len(windows), 3)
        self.assertEqual(windows[0][0], start)
        self.assertEqual(windows[-1][1], end)
        for previous, current in zip(windows, windows[1:]):
            self.assertEqual(previous[1].timestamp() * 1000 + 1, current[0].timestamp() * 1000)


if __name__ == "__main__":
    unittest.main(verbosity=2)
