# Expanded Earthquake Dataset – Data Dictionary

This project now supports historical earthquake catalog extraction and keeps a wider set of event attributes. The data is retrieved from the USGS ComCat/FDSN Event Web Service in GeoJSON format. The API provides catalog search by time and other filters; see the official [USGS Event API documentation](https://earthquake.usgs.gov/fdsnws/event/1/USGS).

## 1. Dataset scope

- **Recent-feed mode:** past hour, day, week or month.
- **Historical mode:** any start and end date supplied by the student. The extractor divides the range into month-sized requests and paginates each request using the API's 20,000-record maximum page size.
- **Optional filters:** minimum and maximum magnitude.
- **Record grain:** one row per USGS event ID. Repeated IDs are removed during transformation and upserted in PostgreSQL.
- **Time basis:** all event and update timestamps are stored in UTC.

For a substantial course dataset, run a one-year historical window such as:

```powershell
python earthquake_etl.py --start-date 2025-01-01 --end-date 2025-12-31
```

To focus on larger and more interpretable events while keeping the extracted dataset more compact:

```powershell
python earthquake_etl.py --start-date 2025-01-01 --end-date 2025-12-31 --min-magnitude 2.5
```

To load the same records into PostgreSQL, use the same arguments with `earthquake_postgres.py`.

## 2. Event fields

| Field | Meaning | Cleaning / use |
|---|---|---|
| `event_id` | USGS event identifier | Required; primary key; duplicate IDs are removed. |
| `magnitude` | Preferred event magnitude | Converted to numeric; values outside the project's broad sanity range are treated as missing. |
| `magnitude_type` | Magnitude scale/type, for example `ml` or `mw` | Trimmed text. Different magnitude types are not assumed to be perfectly interchangeable. |
| `place` | USGS location description | Whitespace normalized; retained as source-provided descriptive text. |
| `event_title` | USGS short event title | Retained for readable event summaries. |
| `event_time_utc` | Time the event occurred | Required; converted from Unix milliseconds to UTC. |
| `updated_time_utc` | Time the catalog record was last updated | Converted to UTC when supplied. |
| `longitude` | Event longitude in decimal degrees | Validated in the range -180 to 180. |
| `latitude` | Event latitude in decimal degrees | Validated in the range -90 to 90. |
| `depth_km` | Event focal depth in kilometres | Validated in the range -100 to 1000. |
| `felt_count` | Number of felt reports recorded by USGS | Non-negative integer; NULL means no count was supplied. |
| `cdi` | Community Decimal Intensity | Retained as a non-negative numeric value when present. |
| `mmi` | Maximum estimated instrumental intensity | Retained as a non-negative numeric value when present. |
| `alert_level` | USGS PAGER alert level | Standardized to `green`, `yellow`, `orange`, `red`; other values become NULL. |
| `significance` | USGS event significance score | Retained as a non-negative integer when supplied. |
| `tsunami` | USGS tsunami flag | Converted to a Boolean. This field alone is not an emergency warning. |
| `event_status` | Catalog review status | Retained as source-provided text. |
| `event_url` | USGS event information URL | Retained as a source link. |
| `event_type_code` / `event_type_name` | Normalized event type | Used to connect records to the `event_types` lookup table. |
| `magnitude_category_code` | Derived magnitude band | `MICRO`, `MINOR`, `LIGHT`, `MODERATE`, `STRONG`, `MAJOR`, `GREAT` or `UNKNOWN`. |
| `depth_category_code` | Derived focal-depth band | `SHALLOW` (<70 km), `INTERMEDIATE` (70 to <300 km), `DEEP` (>=300 km), or `UNKNOWN`. |
| `network_code` | Catalog network code | Uppercased and used for network-level comparisons. |
| `event_code` | Network-specific event code | Retained for catalog traceability. |
| `associated_event_ids` | Related event identifiers supplied by USGS | Kept as source text. |
| `source_codes` | Contributing source identifiers | Kept as source text. |
| `product_types` | Product types associated with the event | Kept as source text, such as origin or phase data. |
| `station_count` | Number of stations used for the origin | Non-negative integer where supplied. |
| `azimuthal_gap` | Largest azimuthal gap in station coverage, degrees | Validated from 0 to 360; lower gaps generally indicate more complete azimuthal coverage. |
| `nearest_station_distance_deg` | Distance to the closest station, degrees | Non-negative numeric value when supplied. |
| `rms_residual` | Root-mean-square travel-time residual | Non-negative numeric value when supplied. |
| `magnitude_error` | Reported magnitude uncertainty | Non-negative numeric value when supplied. |
| `magnitude_station_count` | Number of stations used for magnitude | Non-negative integer when supplied. |
| `horizontal_error_km` | Reported horizontal location uncertainty | Non-negative numeric value when supplied. |
| `depth_error_km` | Reported depth uncertainty | Non-negative numeric value when supplied. |

## 3. Lookup tables

- `magnitude_categories`: project magnitude bands and sorting priority.
- `depth_categories`: project depth bands and sorting priority.
- `event_types`: normalized USGS event types and readable names.

## 4. Main output files

| Output | Contents |
|---|---|
| `outputs/raw_earthquakes.json` | Combined original GeoJSON response for the full run. |
| `outputs/earthquake_data.csv` | Cleaned and enriched flat event dataset. |
| `outputs/run_summary.json` | Number received, accepted, rejected and duplicated; historical date coverage; API request count. |
| `outputs/earthquakes_by_magnitude_category.png` | Event counts by magnitude band. |
| `outputs/daily_earthquake_trend.png` | Daily event counts over the selected date range. |
| `outputs/earthquakes_by_depth_category.png` | Event counts by focal-depth band. |
| `outputs/magnitude_vs_depth.png` | Scatter plot of magnitude against focal depth. |
| `outputs/events_by_reporting_network.png` | Largest contributing reporting networks, when the field is available. |

## 5. Interpretation cautions

1. USGS catalog records can be revised. A repeated extraction may update the magnitude, location, status or other event attributes.
2. Optional catalog attributes are not populated for every event. NULL is retained instead of inventing a value or treating missing as zero.
3. `place` is a descriptive text label, not a standardized country/region dimension. Grouping it identifies repeated USGS place strings, not a definitive administrative-area count.
4. Magnitude scales differ. Always inspect `magnitude_type` before interpreting fine differences between records.
5. Felt reports, intensity, alert and tsunami fields are source catalog attributes and should not be interpreted as complete measures of local impact or as an official warning.
6. This project describes recorded events. It does not forecast earthquakes or estimate future hazard.
