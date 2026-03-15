#!/usr/bin/env python3
"""
Caltrain Schedule App
Fetches real-time Caltrain departure info via the 511 SF Bay API.

Usage:
    python caltrain.py <from_station> [to_station]
    python caltrain.py --list-stations

Get a free API key at: https://511.org/open-data/token
Set it as: export API_511_KEY=your_key_here
"""

import os
import sys
import json
import argparse
from datetime import datetime
import urllib.request
import urllib.parse

API_BASE = "https://api.511.org/transit"
AGENCY = "CT"  # Caltrain agency code

# Common Caltrain station stop codes (511 SF Bay stop IDs)
STATIONS = {
    "sf": ("70011", "San Francisco"),
    "san francisco": ("70011", "San Francisco"),
    "22nd": ("70021", "22nd Street"),
    "bayshore": ("70031", "Bayshore"),
    "ssf": ("70041", "South San Francisco"),
    "south san francisco": ("70041", "South San Francisco"),
    "san bruno": ("70051", "San Bruno"),
    "millbrae": ("70061", "Millbrae"),
    "broadway": ("70071", "Broadway"),
    "burlingame": ("70081", "Burlingame"),
    "san mateo": ("70091", "San Mateo"),
    "hayward park": ("70101", "Hayward Park"),
    "hillsdale": ("70111", "Hillsdale"),
    "belmont": ("70121", "Belmont"),
    "san carlos": ("70131", "San Carlos"),
    "redwood city": ("70141", "Redwood City"),
    "atherton": ("70151", "Atherton"),
    "menlo park": ("70161", "Menlo Park"),
    "palo alto": ("70171", "Palo Alto"),
    "california ave": ("70191", "California Avenue"),
    "california avenue": ("70191", "California Avenue"),
    "san antonio": ("70201", "San Antonio"),
    "mountain view": ("70211", "Mountain View"),
    "sunnyvale": ("70221", "Sunnyvale"),
    "lawrence": ("70231", "Lawrence"),
    "santa clara": ("70241", "Santa Clara"),
    "college park": ("70261", "College Park"),
    "san jose": ("70271", "San Jose Diridon"),
    "diridon": ("70271", "San Jose Diridon"),
    "tamien": ("70281", "Tamien"),
    "capitol": ("70291", "Capitol"),
    "blossom hill": ("70301", "Blossom Hill"),
    "morgan hill": ("70311", "Morgan Hill"),
    "san martin": ("70321", "San Martin"),
    "gilroy": ("70331", "Gilroy"),
}


def get_api_key():
    key = os.environ.get("API_511_KEY")
    if not key:
        print("Error: API_511_KEY environment variable not set.")
        print("Get a free key at: https://511.org/open-data/token")
        print("Then run: export API_511_KEY=your_key_here")
        sys.exit(1)
    return key


def fetch_departures(stop_code: str, api_key: str) -> dict:
    params = urllib.parse.urlencode({
        "api_key": api_key,
        "agency": AGENCY,
        "stopCode": stop_code,
        "format": "json",
    })
    url = f"{API_BASE}/StopMonitoring?{params}"
    with urllib.request.urlopen(url, timeout=10) as resp:
        raw = resp.read()
    # 511 API sometimes prepends a BOM
    return json.loads(raw.decode("utf-8-sig"))


def parse_departures(data: dict) -> list[dict]:
    visits = (
        data.get("ServiceDelivery", {})
            .get("StopMonitoringDelivery", {})
            .get("MonitoredStopVisit", [])
    )
    trips = []
    for v in visits:
        journey = v.get("MonitoredVehicleJourney", {})
        call = journey.get("MonitoredCall", {})

        line = journey.get("LineRef", "")
        dest = journey.get("DestinationName", "Unknown")
        aimed = call.get("AimedDepartureTime") or call.get("AimedArrivalTime", "")
        expected = call.get("ExpectedDepartureTime") or call.get("ExpectedArrivalTime", "")
        platform = call.get("ArrivalPlatformName") or call.get("DeparturePlatformName", "")

        aimed_dt = _parse_dt(aimed)
        expected_dt = _parse_dt(expected)

        trips.append({
            "line": line,
            "destination": dest,
            "aimed": aimed_dt,
            "expected": expected_dt,
            "platform": platform,
        })
    return sorted(trips, key=lambda t: t["aimed"] or datetime.max)


def _parse_dt(s: str):
    if not s:
        return None
    for fmt in ("%Y-%m-%dT%H:%M:%SZ", "%Y-%m-%dT%H:%M:%S%z"):
        try:
            dt = datetime.strptime(s, fmt)
            # Convert to local naive for display
            if dt.tzinfo is not None:
                import time as _time
                offset = -_time.timezone if not _time.daylight else -_time.altzone
                from datetime import timezone, timedelta
                local_dt = dt.astimezone(timezone(timedelta(seconds=offset)))
                return local_dt.replace(tzinfo=None)
            return dt
        except ValueError:
            continue
    return None


def resolve_station(name: str) -> tuple[str, str]:
    key = name.lower().strip()
    if key in STATIONS:
        return STATIONS[key]
    # Fuzzy match
    matches = [(k, v) for k, v in STATIONS.items() if key in k or k in key]
    if len(matches) == 1:
        return matches[0][1]
    if len(matches) > 1:
        names = ", ".join(k for k, _ in matches)
        print(f"Ambiguous station '{name}'. Did you mean: {names}?")
        sys.exit(1)
    print(f"Unknown station '{name}'. Run --list-stations to see options.")
    sys.exit(1)


def print_departures(station_name: str, trips: list[dict], to_station: str = None):
    now = datetime.now()
    print(f"\nDepartures from {station_name}", end="")
    if to_station:
        print(f" toward {to_station}", end="")
    print(f"  [{now.strftime('%H:%M')}]\n")
    print(f"{'Train':<8} {'Destination':<25} {'Scheduled':<10} {'Expected':<10} {'Status':<12} {'Platform'}")
    print("-" * 80)

    shown = 0
    for t in trips:
        dest = t["destination"]
        # Filter by destination if to_station provided
        if to_station and to_station.lower() not in dest.lower():
            continue

        aimed_str = t["aimed"].strftime("%H:%M") if t["aimed"] else "--:--"
        exp = t["expected"] or t["aimed"]
        exp_str = exp.strftime("%H:%M") if exp else "--:--"

        if t["aimed"] and exp:
            delay = int((exp - t["aimed"]).total_seconds() / 60)
            status = f"+{delay} min" if delay > 0 else "On time"
        else:
            status = "Scheduled"

        platform = t["platform"] or "-"
        line = t["line"].replace("CT:", "") if t["line"] else "-"

        print(f"{line:<8} {dest:<25} {aimed_str:<10} {exp_str:<10} {status:<12} {platform}")
        shown += 1
        if shown >= 15:
            break

    if shown == 0:
        print("  No upcoming departures found.")
    print()


def main():
    parser = argparse.ArgumentParser(description="Caltrain schedule lookup")
    parser.add_argument("from_station", nargs="?", help="Departure station")
    parser.add_argument("to_station", nargs="?", help="Destination station (optional filter)")
    parser.add_argument("--list-stations", action="store_true", help="List all known stations")
    args = parser.parse_args()

    if args.list_stations:
        print("\nKnown station names:")
        seen = set()
        for code, label in STATIONS.values():
            if label not in seen:
                print(f"  {label}")
                seen.add(label)
        print()
        return

    if not args.from_station:
        parser.print_help()
        sys.exit(1)

    api_key = get_api_key()
    stop_code, station_name = resolve_station(args.from_station)

    print(f"Fetching departures from {station_name}...")
    try:
        data = fetch_departures(stop_code, api_key)
    except Exception as e:
        print(f"Error fetching data: {e}")
        sys.exit(1)

    trips = parse_departures(data)
    to_name = None
    if args.to_station:
        _, to_name = resolve_station(args.to_station)

    print_departures(station_name, trips, to_name)


if __name__ == "__main__":
    main()
