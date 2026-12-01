"""Test the project's PostgreSQL connection using local .env settings."""

from __future__ import annotations

import os
from getpass import getpass

import psycopg2
from dotenv import load_dotenv


def main() -> None:
    load_dotenv()

    password = os.getenv("DB_PASSWORD", "").strip()
    if not password:
        password = getpass("Enter your PostgreSQL password: ")

    config = {
        "host": os.getenv("DB_HOST", "localhost").strip(),
        "port": int(os.getenv("DB_PORT", "5432").strip()),
        "dbname": os.getenv("DB_NAME", "earthquake_db").strip(),
        "user": os.getenv("DB_USER", "postgres").strip(),
        "password": password,
        "connect_timeout": 10,
    }

    connection = None
    try:
        connection = psycopg2.connect(**config)
        with connection.cursor() as cursor:
            cursor.execute("SELECT current_database(), current_user, version();")
            database_name, username, version = cursor.fetchone()

        print("\nPostgreSQL connection successful.")
        print(f"Database : {database_name}")
        print(f"User     : {username}")
        print(f"Server   : {version.split(',')[0]}")
        print("You can now run the ETL loader.\n")
    except (psycopg2.Error, ValueError) as exc:
        print("\nCould not connect to PostgreSQL.")
        print(f"Details: {exc}")
        print("Check DB_HOST, DB_PORT, DB_NAME, DB_USER and DB_PASSWORD in your .env file.")
        raise SystemExit(1) from exc
    finally:
        if connection is not None:
            connection.close()
            print("PostgreSQL connection closed.")


if __name__ == "__main__":
    main()
