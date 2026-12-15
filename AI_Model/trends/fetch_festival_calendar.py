"""
Fetches, normalizes, and consolidates Indian festival data from the
calendar-bharat GitHub repository across years 2024-2027.

Output JSON schema:
[
  {
    "event": "Pongal",
    "date": "2024-01-15",
    "year": 2024,
    "month": 1,
    "type": "Religious Festival",
    "extras": "on Makara Sankranti day"
  }, ...
]

Usage:
    python fetch_festival_calendar.py

Output:
    AI_Model/trends/festival_calendar.json
"""

import json
import re
from pathlib import Path
from datetime import datetime
import requests

BASE_DIR = Path(__file__).resolve().parent
OUTPUT_JSON = BASE_DIR / "festival_calendar.json"

YEARS_TO_FETCH = [2024, 2025, 2026, 2027]
GITHUB_RAW_TEMPLATE = (
    "https://raw.githubusercontent.com/jayantur13/calendar-bharat/main/calendar/{year}.json"
)


def parse_date_string(date_key: str, year: int) -> str:
    """Converts key string like 'January 15, 2024, Monday' into '2024-01-15'."""
    # Strip day of week if present (e.g. ', Monday')
    clean_str = date_key.split(",")[0].strip() + f", {year}" if len(date_key.split(",")) <= 2 else ", ".join(date_key.split(",")[:2]).strip()

    # Extract pattern like 'January 15, 2024'
    match = re.search(r"([A-Za-z]+)\s+(\d{1,2}),?\s+(\d{4})", date_key)
    if match:
        month_name, day_str, year_str = match.groups()
        try:
            dt = datetime.strptime(f"{month_name} {day_str} {year_str}", "%B %d %Y")
            return dt.strftime("%Y-%m-%d")
        except ValueError:
            pass
    return ""


def main():
    all_events = []

    for year in YEARS_TO_FETCH:
        url = GITHUB_RAW_TEMPLATE.format(year=year)
        print(f"[fetch] Fetching {year} calendar from GitHub...")
        try:
            res = requests.get(url, timeout=15)
            res.raise_for_status()
            data = res.json()
        except Exception as e:
            print(f"[error] Failed to download {year}: {e}")
            continue

        year_str = str(year)
        if year_str not in data:
            print(f"[warn] Unexpected JSON structure for {year}")
            continue

        year_data = data[year_str]
        year_event_count = 0

        for month_name, month_data in year_data.items():
            for date_key, event_details in month_data.items():
                iso_date = parse_date_string(date_key, year)
                if not iso_date:
                    continue

                event_name = event_details.get("event", "").strip()
                if not event_name:
                    continue

                dt_obj = datetime.strptime(iso_date, "%Y-%m-%d")

                all_events.append({
                    "event": event_name,
                    "date": iso_date,
                    "year": year,
                    "month": dt_obj.month,
                    "day": dt_obj.day,
                    "type": event_details.get("type", "").strip(),
                    "extras": event_details.get("extras", "").strip(),
                })
                year_event_count += 1

        print(f"[success] Parsed {year_event_count} events for {year}")

    all_events.sort(key=lambda x: x["date"])

    with open(OUTPUT_JSON, "w", encoding="utf-8") as f:
        json.dump(all_events, f, indent=2, ensure_ascii=False)

    print(f"\n[done] Consolidated {len(all_events)} festival records across 2024-2027.")
    print(f"[done] Saved to {OUTPUT_JSON}")


if __name__ == "__main__":
    main()