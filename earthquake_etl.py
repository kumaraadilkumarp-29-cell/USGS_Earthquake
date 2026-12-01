"""Extract, validate, enrich and visualize USGS earthquake catalog data.

Supports both quick recent-event GeoJSON feeds and historical date-range
queries against the USGS FDSN Event Web Service.
"""

from __future__ import annotations

import argparse
import json
import math
import re
from datetime import date, datetime, time, timedelta, timezone
from pathlib import Path
from typing import Any, Iterator

import matplotlib.pyplot as plt
import pandas as pd
import requests

USGS_FEEDS = {
    "hour": "https://earthquake.usgs.gov/earthquakes/feed/v1.0/summary/all_hour.geojson",
    "day": "https://earthquake.usgs.gov/earthquakes/feed/v1.0/summary/all_day.geojson",
    "week": "https://earthquake.usgs.gov/earthquakes/feed/v1.0/summary/all_week.geojson",
    "month": "https://earthquake.usgs.gov/earthquakes/feed/v1.0/summary/all_month.geojson",
}
USGS_QUERY_URL = "https://earthquake.usgs.gov/fdsnws/event/1/query"
USER_AGENT = "USGS-Earthquake-ETL-Student-Project/2.0 (educational use)"
PAGE_SIZE = 20_000  # USGS FDSN Event API maximum page size.

MAGNITUDE_CATEGORIES = [
    {"code": "MICRO", "label": "Micro", "min": None, "max": 1.99, "rank": 1},
    {"code": "MINOR", "label": "Minor", "min": 2.00, "max": 3.99, "rank": 2},
    {"code": "LIGHT", "label": "Light", "min": 4.00, "max": 4.99, "rank": 3},
    {"code": "MODERATE", "label": "Moderate", "min": 5.00, "max": 5.99, "rank": 4},
    {"code": "STRONG", "label": "Strong", "min": 6.00, "max": 6.99, "rank": 5},
    {"code": "MAJOR", "label": "Major", "min": 7.00, "max": 7.99, "rank": 6},
    {"code": "GREAT", "label": "Great", "min": 8.00, "max": None, "rank": 7},
    {"code": "UNKNOWN", "label": "Unknown", "min": None, "max": None, "rank": 0},
]

DEPTH_CATEGORIES = [
    {"code": "SHALLOW", "label": "Shallow (<70 km)", "min": None, "max": 69.999, "rank": 1},
    {"code": "INTERMEDIATE", "label": "Intermediate (70–300 km)", "min": 70.0, "max": 299.999, "rank": 2},
    {"code": "DEEP", "label": "Deep (>=300 km)", "min": 300.0, "max": None, "rank": 3},
    {"code": "UNKNOWN", "label": "Unknown", "min": None, "max": None, "rank": 0},
]

EXPECTED_COLUMNS = [
    "event_id", "magnitude", "magnitude_type", "place", "event_title",
    "event_time_utc", "updated_time_utc", "longitude", "latitude", "depth_km",
    "felt_count", "cdi", "mmi", "alert_level", "significance", "tsunami",
    "event_status", "event_url", "event_type_code", "event_type_name",
    "magnitude_category_code", "depth_category_code", "network_code", "event_code",
    "associated_event_ids", "source_codes", "product_types", "station_count",
    "azimuthal_gap", "nearest_station_distance_deg", "rms_residual",
    "magnitude_error", "magnitude_station_count", "horizontal_error_km", "depth_error_km",
]


def clean_text(value: Any, default: str | None = None) -> str | None:
    """Trim and collapse whitespace without changing original name casing."""
    if value is None:
        return default
    text = re.sub(r"\s+", " ", str(value)).strip()
    return text if text else default


def to_number(value: Any) -> float | None:
    """Convert values to finite floats; return None for missing/invalid values."""
    if value is None or value == "":
        return None
    try:
        number = float(value)
    except (TypeError, ValueError):
        return None
    return number if math.isfinite(number) else None


def nonnegative_number(value: Any, maximum: float | None = None) -> float | None:
    number = to_number(value)
    if number is None or number < 0 or (maximum is not None and number > maximum):
        return None
    return number


def nonnegative_integer(value: Any) -> int | None:
    number = nonnegative_number(value)
    if number is None:
        return None
    return int(number)


def valid_coordinate(value: Any, low: float, high: float) -> float | None:
    number = to_number(value)
    if number is None or not low <= number <= high:
        return None
    return number


def to_bool(value: Any) -> bool:
    if isinstance(value, bool):
        return value
    if value is None:
        return False
    if isinstance(value, (int, float)):
        return value != 0
    return str(value).strip().lower() in {"1", "true", "yes", "y"}


def magnitude_category(magnitude: float | None) -> str:
    """Map magnitude to the project's analysis bands."""
    if magnitude is None:
        return "UNKNOWN"
    if magnitude < 2.0:
        return "MICRO"
    if magnitude < 4.0:
        return "MINOR"
    if magnitude < 5.0:
        return "LIGHT"
    if magnitude < 6.0:
        return "MODERATE"
    if magnitude < 7.0:
        return "STRONG"
    if magnitude < 8.0:
        return "MAJOR"
    return "GREAT"


def depth_category(depth_km: float | None) -> str:
    """Classify focal depth using broad descriptive depth bands."""
    if depth_km is None:
        return "UNKNOWN"
    if depth_km < 70.0:
        return "SHALLOW"
    if depth_km < 300.0:
        return "INTERMEDIATE"
    return "DEEP"


def normalize_event_type(value: Any) -> tuple[str, str]:
    display_name = clean_text(value, "unknown") or "unknown"
    code = re.sub(r"[^a-z0-9]+", "_", display_name.lower()).strip("_") or "unknown"
    return code[:40], display_name[:80]


def parse_utc_milliseconds(value: Any) -> datetime | None:
    number = to_number(value)
    if number is None:
        return None
    try:
        return datetime.fromtimestamp(number / 1000.0, tz=timezone.utc)
    except (OverflowError, OSError, ValueError):
        return None


def parse_input_datetime(value: str, *, is_end: bool = False) -> datetime:
    """Parse YYYY-MM-DD or ISO datetime input and return a UTC-aware datetime."""
    raw = value.strip()
    try:
        if len(raw) == 10:
            parsed_date = date.fromisoformat(raw)
            parsed = datetime.combine(parsed_date, time.max if is_end else time.min)
        else:
            parsed = datetime.fromisoformat(raw.replace("Z", "+00:00"))
            if parsed.tzinfo is None:
                parsed = parsed.replace(tzinfo=timezone.utc)
            parsed = parsed.astimezone(timezone.utc)
    except ValueError as exc:
        raise ValueError(f"Invalid date/time '{value}'. Use YYYY-MM-DD or ISO 8601.") from exc
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=timezone.utc)
    return parsed.astimezone(timezone.utc)


def iso_utc(value: datetime) -> str:
    return value.astimezone(timezone.utc).isoformat(timespec="milliseconds").replace("+00:00", "Z")


def month_windows(start: datetime, end: datetime) -> Iterator[tuple[datetime, datetime]]:
    """Split a date range into non-overlapping month-sized API requests."""
    cursor = start
    while cursor <= end:
        if cursor.month == 12:
            next_month = datetime(cursor.year + 1, 1, 1, tzinfo=timezone.utc)
        else:
            next_month = datetime(cursor.year, cursor.month + 1, 1, tzinfo=timezone.utc)
        chunk_end = min(end, next_month - timedelta(milliseconds=1))
        yield cursor, chunk_end
        cursor = chunk_end + timedelta(milliseconds=1)


def _request_json(session: requests.Session, url: str, params: dict[str, Any] | None = None) -> dict[str, Any]:
    response = session.get(
        url,
        params=params,
        headers={"User-Agent": USER_AGENT, "Accept": "application/geo+json, application/json"},
        timeout=60,
    )
    response.raise_for_status()
    payload = response.json()
    if not isinstance(payload, dict) or not isinstance(payload.get("features"), list):
        raise ValueError("The USGS response did not contain a GeoJSON 'features' list.")
    return payload


def fetch_earthquakes(
    period: str = "month",
    start_date: str | None = None,
    end_date: str | None = None,
    min_magnitude: float | None = None,
    max_magnitude: float | None = None,
) -> dict[str, Any]:
    """Fetch a recent summary feed or a paginated historical catalog date range.

    Historical ranges are split into month-sized windows and each window is
    paginated in pages of up to 20,000 events to avoid the FDSN API result cap.
    """
    with requests.Session() as session:
        if start_date or end_date:
            if not start_date or not end_date:
                raise ValueError("Provide both --start-date and --end-date for a historical search.")
            start = parse_input_datetime(start_date, is_end=False)
            end = parse_input_datetime(end_date, is_end=True)
            if start > end:
                raise ValueError("start-date must be earlier than or equal to end-date.")
            if end > datetime.now(timezone.utc):
                raise ValueError("end-date cannot be in the future; use a date up to today (UTC).")
            if min_magnitude is not None and max_magnitude is not None and min_magnitude > max_magnitude:
                raise ValueError("min-magnitude cannot be greater than max-magnitude.")

            all_features: list[dict[str, Any]] = []
            request_count = 0
            window_count = 0
            for chunk_start, chunk_end in month_windows(start, end):
                window_count += 1
                offset = 1
                while True:
                    params: dict[str, Any] = {
                        "format": "geojson",
                        "starttime": iso_utc(chunk_start),
                        "endtime": iso_utc(chunk_end),
                        "orderby": "time-asc",
                        "limit": PAGE_SIZE,
                        "offset": offset,
                    }
                    if min_magnitude is not None:
                        params["minmagnitude"] = min_magnitude
                    if max_magnitude is not None:
                        params["maxmagnitude"] = max_magnitude
                    payload = _request_json(session, USGS_QUERY_URL, params)
                    page = payload["features"]
                    all_features.extend(page)
                    request_count += 1
                    print(
                        f"Historical window {window_count}: {iso_utc(chunk_start)[:10]} to "
                        f"{iso_utc(chunk_end)[:10]} | page offset {offset} | {len(page)} events"
                    )
                    if len(page) < PAGE_SIZE:
                        break
                    offset += PAGE_SIZE

            return {
                "type": "FeatureCollection",
                "metadata": {
                    "title": "USGS Earthquake Catalog - Historical Query",
                    "requested_start_utc": iso_utc(start),
                    "requested_end_utc": iso_utc(end),
                    "min_magnitude": min_magnitude,
                    "max_magnitude": max_magnitude,
                    "month_windows": window_count,
                    "api_requests": request_count,
                    "generated": int(datetime.now(timezone.utc).timestamp() * 1000),
                },
                "features": all_features,
            }

        if min_magnitude is not None or max_magnitude is not None:
            raise ValueError("Magnitude filters are supported in historical mode; provide both --start-date and --end-date.")
        if period not in USGS_FEEDS:
            raise ValueError(f"Unsupported period '{period}'. Choose: {', '.join(USGS_FEEDS)}")
        return _request_json(session, USGS_FEEDS[period])


def transform_features(features: list[dict[str, Any]]) -> tuple[pd.DataFrame, dict[str, int]]:
    """Validate, standardize, enrich and deduplicate USGS GeoJSON records."""
    rows: list[dict[str, Any]] = []
    seen_ids: set[str] = set()
    rejected = 0
    duplicates = 0

    for feature in features:
        if not isinstance(feature, dict):
            rejected += 1
            continue
        event_id = clean_text(feature.get("id"))
        properties = feature.get("properties") or {}
        geometry = feature.get("geometry") or {}
        if not event_id or not isinstance(properties, dict) or not isinstance(geometry, dict):
            rejected += 1
            continue
        if event_id in seen_ids:
            duplicates += 1
            continue

        event_time = parse_utc_milliseconds(properties.get("time"))
        if event_time is None:
            rejected += 1
            continue

        # GeoJSON coordinates are ordered as longitude, latitude, depth (km).
        coordinates = geometry.get("coordinates") or []
        if not isinstance(coordinates, (list, tuple)):
            coordinates = []
        longitude = valid_coordinate(coordinates[0], -180.0, 180.0) if len(coordinates) > 0 else None
        latitude = valid_coordinate(coordinates[1], -90.0, 90.0) if len(coordinates) > 1 else None
        depth = valid_coordinate(coordinates[2], -100.0, 1000.0) if len(coordinates) > 2 else None

        magnitude = to_number(properties.get("mag"))
        if magnitude is not None and not -2.0 <= magnitude <= 10.0:
            magnitude = None

        event_type_code, event_type_name = normalize_event_type(properties.get("type"))
        alert = clean_text(properties.get("alert"))
        alert = alert.lower() if alert and alert.lower() in {"green", "yellow", "orange", "red"} else None
        felt = nonnegative_integer(properties.get("felt"))
        significance = nonnegative_integer(properties.get("sig"))

        rows.append({
            "event_id": event_id,
            "magnitude": magnitude,
            "magnitude_type": clean_text(properties.get("magType")),
            "place": clean_text(properties.get("place"), "Unknown location"),
            "event_title": clean_text(properties.get("title")),
            "event_time_utc": event_time,
            "updated_time_utc": parse_utc_milliseconds(properties.get("updated")),
            "longitude": longitude,
            "latitude": latitude,
            "depth_km": depth,
            "felt_count": felt,
            "cdi": nonnegative_number(properties.get("cdi")),
            "mmi": nonnegative_number(properties.get("mmi")),
            "alert_level": alert,
            "significance": significance,
            "tsunami": to_bool(properties.get("tsunami")),
            "event_status": clean_text(properties.get("status")),
            "event_url": clean_text(properties.get("url")),
            "event_type_code": event_type_code,
            "event_type_name": event_type_name,
            "magnitude_category_code": magnitude_category(magnitude),
            "depth_category_code": depth_category(depth),
            "network_code": (clean_text(properties.get("net")) or "").upper() or None,
            "event_code": clean_text(properties.get("code")),
            "associated_event_ids": clean_text(properties.get("ids")),
            "source_codes": clean_text(properties.get("sources")),
            "product_types": clean_text(properties.get("types")),
            "station_count": nonnegative_integer(properties.get("nst")),
            "azimuthal_gap": nonnegative_number(properties.get("gap"), 360.0),
            "nearest_station_distance_deg": nonnegative_number(properties.get("dmin")),
            "rms_residual": nonnegative_number(properties.get("rms")),
            "magnitude_error": nonnegative_number(properties.get("magError")),
            "magnitude_station_count": nonnegative_integer(properties.get("magNst")),
            "horizontal_error_km": nonnegative_number(properties.get("horizontalError")),
            "depth_error_km": nonnegative_number(properties.get("depthError")),
        })
        seen_ids.add(event_id)

    dataframe = pd.DataFrame(rows, columns=EXPECTED_COLUMNS)
    if not dataframe.empty:
        dataframe = dataframe.sort_values("event_time_utc", ascending=False).reset_index(drop=True)

    stats = {
        "received": len(features),
        "accepted": len(dataframe),
        "rejected": rejected,
        "duplicates": duplicates,
    }
    return dataframe, stats


def save_raw_json(payload: dict[str, Any], output_dir: Path) -> Path:
    output_dir.mkdir(parents=True, exist_ok=True)
    path = output_dir / "raw_earthquakes.json"
    path.write_text(json.dumps(payload, indent=2, ensure_ascii=False), encoding="utf-8")
    return path


def create_visualizations(dataframe: pd.DataFrame, output_dir: Path) -> list[Path]:
    """Create descriptive plots from the transformed dataset."""
    output_dir.mkdir(parents=True, exist_ok=True)
    created: list[Path] = []
    if dataframe.empty:
        return created

    category_order = ["MICRO", "MINOR", "LIGHT", "MODERATE", "STRONG", "MAJOR", "GREAT", "UNKNOWN"]
    category_counts = dataframe["magnitude_category_code"].value_counts().reindex(category_order, fill_value=0)
    fig, ax = plt.subplots(figsize=(9, 5))
    category_counts.plot(kind="bar", ax=ax)
    ax.set_title("Earthquake Events by Magnitude Category")
    ax.set_xlabel("Magnitude category")
    ax.set_ylabel("Number of events")
    ax.tick_params(axis="x", rotation=30)
    fig.tight_layout()
    path = output_dir / "earthquakes_by_magnitude_category.png"
    fig.savefig(path, dpi=150)
    plt.close(fig)
    created.append(path)

    daily = dataframe.assign(event_date=pd.to_datetime(dataframe["event_time_utc"]).dt.date)
    daily_counts = daily.groupby("event_date").size().sort_index()
    fig, ax = plt.subplots(figsize=(10, 5))
    daily_counts.plot(kind="line", marker="o", ax=ax)
    ax.set_title("Daily Earthquake Event Count")
    ax.set_xlabel("UTC date")
    ax.set_ylabel("Number of events")
    fig.autofmt_xdate()
    fig.tight_layout()
    path = output_dir / "daily_earthquake_trend.png"
    fig.savefig(path, dpi=150)
    plt.close(fig)
    created.append(path)

    depth_order = ["SHALLOW", "INTERMEDIATE", "DEEP", "UNKNOWN"]
    depth_counts = dataframe["depth_category_code"].value_counts().reindex(depth_order, fill_value=0)
    fig, ax = plt.subplots(figsize=(8, 5))
    depth_counts.plot(kind="bar", ax=ax)
    ax.set_title("Earthquake Events by Focal-Depth Category")
    ax.set_xlabel("Depth category")
    ax.set_ylabel("Number of events")
    ax.tick_params(axis="x", rotation=20)
    fig.tight_layout()
    path = output_dir / "earthquakes_by_depth_category.png"
    fig.savefig(path, dpi=150)
    plt.close(fig)
    created.append(path)

    scatter_data = dataframe.dropna(subset=["magnitude", "depth_km"])
    if not scatter_data.empty:
        fig, ax = plt.subplots(figsize=(8, 5))
        ax.scatter(scatter_data["depth_km"], scatter_data["magnitude"], alpha=0.45)
        ax.set_title("Earthquake Magnitude vs. Focal Depth")
        ax.set_xlabel("Depth (km)")
        ax.set_ylabel("Magnitude")
        fig.tight_layout()
        path = output_dir / "magnitude_vs_depth.png"
        fig.savefig(path, dpi=150)
        plt.close(fig)
        created.append(path)

    if dataframe["network_code"].notna().any():
        network_counts = dataframe["network_code"].fillna("UNKNOWN").value_counts().head(12).sort_values()
        fig, ax = plt.subplots(figsize=(9, 6))
        network_counts.plot(kind="barh", ax=ax)
        ax.set_title("Top Reporting Networks by Event Count")
        ax.set_xlabel("Number of events")
        ax.set_ylabel("USGS network code")
        fig.tight_layout()
        path = output_dir / "events_by_reporting_network.png"
        fig.savefig(path, dpi=150)
        plt.close(fig)
        created.append(path)

    return created


def run_pipeline(
    period: str = "month",
    output_dir: str | Path = "outputs",
    start_date: str | None = None,
    end_date: str | None = None,
    min_magnitude: float | None = None,
    max_magnitude: float | None = None,
) -> tuple[pd.DataFrame, dict[str, int]]:
    output_path = Path(output_dir)
    if start_date or end_date:
        print(f"Extracting historical USGS catalog data from {start_date} through {end_date}...")
    else:
        print(f"Extracting USGS earthquake data for the past {period}...")

    payload = fetch_earthquakes(period, start_date, end_date, min_magnitude, max_magnitude)
    raw_path = save_raw_json(payload, output_path)
    dataframe, stats = transform_features(payload["features"])
    csv_path = output_path / "earthquake_data.csv"
    dataframe.to_csv(csv_path, index=False, date_format="%Y-%m-%dT%H:%M:%SZ")
    charts = create_visualizations(dataframe, output_path)

    summary = {
        **stats,
        "title": payload.get("metadata", {}).get("title", "USGS earthquake data"),
        "historical_start_utc": payload.get("metadata", {}).get("requested_start_utc"),
        "historical_end_utc": payload.get("metadata", {}).get("requested_end_utc"),
        "api_requests": payload.get("metadata", {}).get("api_requests", 1),
        "min_magnitude_filter": min_magnitude,
        "max_magnitude_filter": max_magnitude,
        "output_csv": str(csv_path),
        "chart_count": len(charts),
    }
    (output_path / "run_summary.json").write_text(json.dumps(summary, indent=2), encoding="utf-8")

    print("\nETL extraction and transformation completed.")
    print(f"USGS feed title : {summary['title']}")
    if summary["historical_start_utc"]:
        print(f"Date range      : {summary['historical_start_utc']} to {summary['historical_end_utc']}")
    print(f"API requests    : {summary['api_requests']}")
    print(f"Raw JSON        : {raw_path}")
    print(f"Clean CSV       : {csv_path}")
    print(f"Records received: {stats['received']}")
    print(f"Records accepted: {stats['accepted']}")
    print(f"Records rejected: {stats['rejected']}")
    print(f"Duplicates      : {stats['duplicates']}")
    print(f"Summary JSON    : {output_path / 'run_summary.json'}")
    for chart in charts:
        print(f"Chart created   : {chart}")
    return dataframe, stats


def add_common_arguments(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("--period", choices=sorted(USGS_FEEDS), default="month", help="Recent feed period when no date range is provided (default: month).")
    parser.add_argument("--start-date", help="Historical range start: YYYY-MM-DD (UTC). Must be used with --end-date.")
    parser.add_argument("--end-date", help="Historical range end: YYYY-MM-DD (UTC). Must be used with --start-date.")
    parser.add_argument("--min-magnitude", type=float, help="Optional minimum magnitude for historical catalog queries.")
    parser.add_argument("--max-magnitude", type=float, help="Optional maximum magnitude for historical catalog queries.")
    parser.add_argument("--output-dir", default="outputs", help="Folder for raw JSON, clean CSV, run summary and charts.")


def main() -> None:
    parser = argparse.ArgumentParser(description="USGS Earthquake ETL - recent or historical earthquake catalog data.")
    add_common_arguments(parser)
    args = parser.parse_args()
    run_pipeline(args.period, args.output_dir, args.start_date, args.end_date, args.min_magnitude, args.max_magnitude)


if __name__ == "__main__":
    main()
