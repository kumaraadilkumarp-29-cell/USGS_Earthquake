# ETL Pipeline using USGS Earthquake API and PostgreSQL

**Project topic:** Global Earthquake Data Analysis using the USGS API  
**Technology:** Python, Requests, Pandas, Matplotlib, PostgreSQL, pgAdmin 4 / psql  
**Grading alignment:** Extraction (3), Transformation & Cleaning (7), Business SQL Queries (5)

This is an educational ETL project. It extracts earthquake records from the official USGS GeoJSON services, cleans and enriches the records, generates analysis outputs and loads the data into PostgreSQL. It does not build a frontend or dashboard.

## 1. Business problem

Emergency-management analysts, researchers and infrastructure planners need a consistent way to examine recorded earthquake activity over time. A single recent feed can show current activity, but a historical catalog allows comparisons across months and years. Raw records also contain optional fields, inconsistent text and values that need validation before analysis.

The project addresses these questions:

- How many earthquake events were recorded over a selected period, and how does activity change by day, month and year?
- Which magnitude and focal-depth categories contain the most events?
- Which USGS reporting networks contribute the most event records?
- What were the strongest events in each month and event type?
- How do felt reports, significance, station coverage and reported location uncertainty vary across events?
- Which events include a tsunami flag or PAGER alert-level value?

The fields are useful because magnitude, time, location, depth, network, felt reports and catalog-quality indicators describe different aspects of the recorded event. Missing optional information is preserved as NULL rather than invented.

## 2. Data sources

**Recent feeds:** https://earthquake.usgs.gov/earthquakes/feed/v1.0/geojson.php  
**Historical catalog API:** https://earthquake.usgs.gov/fdsnws/event/1/USGS  
**USGS data developer resources:** https://earthquake.usgs.gov/data/software/

Recent summary feeds cover the past hour, day, week or month. The FDSN Event Web Service supports historical catalog queries using start and end times and filters. Historical mode divides the requested period into month-sized windows and paginates each window so a large result set is not restricted to a single page.

No API key is required for the public USGS query used here. Use the official documentation links above to review API parameters and data definitions.

## 3. Project files

| File | Purpose |
|---|---|
| `earthquake_etl.py` | Extracts recent or historical data, transforms the GeoJSON records, writes JSON/CSV and charts. |
| `earthquake_postgres.py` | Runs the ETL process and inserts or updates the cleaned records in PostgreSQL. |
| `python_pgadmin_connection.py` | Tests the local PostgreSQL connection. |
| `earthquake_db.sql` | Creates and upgrades database tables and provides 25 business/data-quality SQL queries. |
| `DATA_DICTIONARY.md` | Describes the expanded dataset fields, output files and interpretation rules. |
| `ETL_Pipeline_USGS_Earthquakes.docx` | Detailed project guide and editable student-information fields. |
| `.env.example` | Template for local PostgreSQL connection details. |
| `requirements.txt` | Required Python packages. |
| `test_etl.py` | Offline tests for cleaning, enrichment, date parsing and month-window logic. |
| `outputs/` | Generated raw JSON, clean CSV, run summary and visualizations. |

## 4. Setup on Windows / VS Code

1. Extract the ZIP file.
2. Open VS Code → **File → Open Folder** → select `USGS_Earthquake_ETL_Project`.
3. Open **Terminal → New Terminal**.
4. Create and activate the virtual environment:

```powershell
python -m venv venv
.\venv\Scripts\Activate.ps1
```

If PowerShell blocks activation in the current terminal:

```powershell
Set-ExecutionPolicy -Scope Process -ExecutionPolicy Bypass
.\venv\Scripts\Activate.ps1
```

5. Install packages:

```powershell
python -m pip install -r requirements.txt
```

## 5. Extraction modes – collect more data

### A. Recent feed mode

Choose a ready-made feed window:

```powershell
python earthquake_etl.py --period month
python earthquake_etl.py --period week
python earthquake_etl.py --period day
python earthquake_etl.py --period hour
```

The default is `month`, which retrieves the USGS summary feed for the past 30 days.

### B. Historical date-range mode (recommended for a larger course project)

Use the FDSN catalog API to retrieve a larger historical range. The extractor splits it into month-sized requests and paginates results within each month.

Example: all available events for calendar year 2025:

```powershell
python earthquake_etl.py --start-date 2025-01-01 --end-date 2025-12-31
```

Example: five years of catalog data:

```powershell
python earthquake_etl.py --start-date 2021-01-01 --end-date 2025-12-31
```

Optional magnitude filter for a smaller and more focused dataset:

```powershell
python earthquake_etl.py --start-date 2025-01-01 --end-date 2025-12-31 --min-magnitude 2.5
```

To retrieve only an interval of magnitude values:

```powershell
python earthquake_etl.py --start-date 2025-01-01 --end-date 2025-12-31 --min-magnitude 3 --max-magnitude 6
```

Use both dates together. Dates are interpreted in UTC. `--min-magnitude` and `--max-magnitude` are optional and apply to historical catalog mode. The API's page limit is handled internally; each month may require more than one request. Large ranges can take longer and create larger output files.

## 6. Transformation and cleaning

The program validates and standardizes the incoming data:

- Removes records without an event ID or valid event timestamp.
- Removes repeated event IDs, including duplicates that may appear across API windows.
- Converts Unix millisecond timestamps to UTC-aware datetimes.
- Reads GeoJSON coordinates in the correct order: longitude, latitude, depth.
- Checks latitude, longitude, depth, magnitude, counts and uncertainty fields against sensible ranges.
- Trims text and collapses repeated whitespace.
- Standardizes alert values to lowercase accepted values.
- Preserves optional missing values as NULL / blank instead of replacing them with invented values or zero.
- Derives magnitude and focal-depth categories for grouped analysis.

The expanded dataset includes the USGS event identifier, magnitude/type, place/title, origin and update time, coordinates, depth, felt count, CDI/MMI, alert, significance, tsunami flag, event status and URL, event type, network code, event code, associated IDs, contributing sources, product types, station count, azimuthal gap, nearest-station distance, RMS residual, magnitude error, magnitude station count, horizontal error and depth error.

See `DATA_DICTIONARY.md` for the full field-by-field definitions and interpretation cautions.

## 7. Output files and visualizations

After a successful extraction, the `outputs` folder contains:

- `raw_earthquakes.json` – original GeoJSON response or combined historical response.
- `earthquake_data.csv` – cleaned and enriched records.
- `run_summary.json` – extraction range, API request count and data-quality counts.
- `earthquakes_by_magnitude_category.png` – event counts by magnitude band.
- `daily_earthquake_trend.png` – daily event count trend.
- `earthquakes_by_depth_category.png` – event counts by focal-depth band.
- `magnitude_vs_depth.png` – scatter plot of magnitude against depth.
- `events_by_reporting_network.png` – leading reporting networks when network data is available.

The charts are supporting analysis outputs, not a frontend/dashboard.

## 8. PostgreSQL setup and connection

1. Open pgAdmin 4 and connect to your PostgreSQL server.
2. Right-click **Databases → Create → Database**.
3. Set the database name to `earthquake_db` and save.
4. Select `earthquake_db` → **Tools → Query Tool**.
5. Open `earthquake_db.sql` in VS Code and execute the complete file in pgAdmin Query Tool. It creates the fact and lookup tables, adds indexes, seeds category data and upgrades the earlier project schema if present.

### Configure your own connection

Copy the environment template:

```powershell
copy .env.example .env
```

Open `.env` and update your own details:

```text
DB_HOST=localhost
DB_PORT=5432
DB_NAME=earthquake_db
DB_USER=postgres
DB_PASSWORD=
```

Enter your own PostgreSQL password after `DB_PASSWORD=` or leave it blank to be prompted securely. Keep `.env` private. Do not include it in a submitted ZIP or share the password.

Test the connection:

```powershell
python python_pgadmin_connection.py
```

### Optional psql command-line connection

```powershell
psql -h localhost -p 5432 -U postgres -d earthquake_db
```

Replace values if your PostgreSQL setup uses another host, port, username or database name.

## 9. Load the data into PostgreSQL

For the recent one-month feed:

```powershell
python earthquake_postgres.py --period month
```

For a larger historical dataset:

```powershell
python earthquake_postgres.py --start-date 2025-01-01 --end-date 2025-12-31
```

For a filtered historical dataset:

```powershell
python earthquake_postgres.py --start-date 2025-01-01 --end-date 2025-12-31 --min-magnitude 2.5
```

The loader uses the event ID as a primary key and `INSERT ... ON CONFLICT DO UPDATE`. Re-running the pipeline updates changed records and adds new records without creating duplicate event IDs.

## 10. Verify loaded data in pgAdmin

```sql
SELECT COUNT(*) AS total_events
FROM earthquake_events;

SELECT event_id, magnitude, place, event_time_utc, depth_km, network_code
FROM earthquake_events
ORDER BY event_time_utc DESC
LIMIT 20;
```

Check coverage by year:

```sql
SELECT EXTRACT(YEAR FROM event_time_utc AT TIME ZONE 'UTC')::int AS event_year,
       COUNT(*) AS event_count
FROM earthquake_events
GROUP BY event_year
ORDER BY event_year;
```

## 11. Business queries

Execute the query sections in `earthquake_db.sql`. It contains 25 questions covering total counts, magnitude categories, place descriptions, daily/monthly trends, alert and tsunami flags, event types, strongest events, cumulative totals, moving averages, felt reports, depth categories, missing-value checks, reporting networks, station coverage, uncertainty fields, correlations and yearly strong-event counts.

SQL concepts demonstrated include `SELECT`, `WHERE`, `COUNT`, `AVG`, `MAX`, `MIN`, `GROUP BY`, `ORDER BY`, `LIMIT`, `LEFT JOIN`, `JOIN`, `CASE`, `COALESCE`, CTEs, `ROW_NUMBER`, `SUM OVER`, moving window frames, `FILTER`, `HAVING` and `CORR`.

## 12. Run offline tests

The transformation and historical-window tests do not need internet or PostgreSQL:

```powershell
python -m unittest -v test_etl.py
```

## 13. Grading rubric mapping

| Component | What the project demonstrates | Marks |
|---|---|---:|
| Extraction | Official USGS REST API, recent feeds, historical date-range queries, pagination, source response validation. | 3 |
| Transformation & Cleaning | Duplicate removal, timestamp conversion, numeric/range validation, missing-value handling, standardization, derived categories, CSV output and visualizations. | 7 |
| Business Queries | PostgreSQL relational design and 25 meaningful queries using joins, grouping, CTEs, aggregates and window functions. | 5 |

## 14. Student details

Update your personal information in the **STUDENT DETAILS** table in `ETL_Pipeline_USGS_Earthquakes.docx` before submission. Database credentials belong only in your local `.env` file, not in the report or ZIP.

## 15. Limitations and troubleshooting

- API timeout / connection error: check internet access and retry. Large historical date ranges may take longer.
- `ModuleNotFoundError`: activate `venv` and run `python -m pip install -r requirements.txt`.
- `password authentication failed`: verify DB_USER and DB_PASSWORD in `.env`.
- `database does not exist`: create `earthquake_db` and confirm DB_NAME.
- `connection refused`: ensure the PostgreSQL service is running and DB_HOST / DB_PORT are correct.
- `relation earthquake_events does not exist`: execute `earthquake_db.sql` in the Query Tool for `earthquake_db`.
- No events loaded: check the selected time period and filters, then inspect `outputs/run_summary.json`.
- Row counts can change: USGS catalog information is updated and reviewed over time; the same query may return revised information later.
- A tsunami flag or alert value is a catalog attribute, not a complete local warning. The project does not forecast earthquakes or estimate future risk.

### Official references

- USGS GeoJSON summary feeds: https://earthquake.usgs.gov/earthquakes/feed/v1.0/geojson.php
- USGS Earthquake Catalog FDSN Event API: https://earthquake.usgs.gov/fdsnws/event/1/USGS
- USGS developer resources: https://earthquake.usgs.gov/data/software/
