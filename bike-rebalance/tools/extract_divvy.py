"""Get a Chicago subnetwork and endpoint counts from Divvy's 2014 station/trip archive."""
import argparse
import csv
from collections import defaultdict
from datetime import date
from io import BytesIO, TextIOWrapper
from pathlib import Path
from zipfile import ZipFile

from openpyxl import load_workbook

from build_groups import ROOT, STATION_CAPACITY, distance, save

ARCHIVE = "https://divvy-tripdata.s3.amazonaws.com/Divvy_Stations_Trips_2014_Q1Q2.zip"
STATIONS = "Divvy_Stations_2014-Q1Q2.xlsx"
TRIPS = "Divvy_Trips_2014_Q1Q2.csv"
# Fixed hypothetical depot in the Loop. The depot and sample do not depend on trip targets.
DEPOT = {"latitude": 41.8815, "longitude": -87.6315}


def select_stations(archive):
    with archive.open(STATIONS) as member:
        workbook = load_workbook(BytesIO(member.read()), read_only=True, data_only=True)
    with_sheet = iter(workbook.active.values)
    header = next(with_sheet)
    candidates = []
    for values in with_sheet:
        row = dict(zip(header, values))
        if row["dpcapacity"] < STATION_CAPACITY or row["online date"].date() > date(2014, 1, 1):
            continue
        candidates.append({
            "id": int(row["id"]), "name": row["name"], "latitude": row["latitude"],
            "longitude": row["longitude"], "station_capacity": int(row["dpcapacity"]),
        })
    workbook.close()
    return sorted(candidates, key=lambda s: (distance(s, DEPOT), s["id"]))[:15]


def trip_counts(archive, stations):
    ids = {str(station["id"]) for station in stations}
    counts = defaultdict(lambda: [0, 0])
    with archive.open(TRIPS) as member:
        rows = csv.DictReader(TextIOWrapper(member, encoding="utf-8-sig"))
        for row in rows:
            for index, (sid, stamp) in enumerate((("from_station_id", "starttime"), ("to_station_id", "stoptime"))):
                if row[sid] not in ids:
                    continue
                day, time = row[stamp].split()
                hour = int(time.split(":")[0])
                window = "morning" if 8 <= hour < 10 else "midday" if 13 <= hour < 15 else None
                month, day_number, year = map(int, day.split("/"))
                if window and year == 2014 and month <= 3:
                    counts[f"{year:04}-{month:02}-{day_number:02}", window, int(row[sid])][index] += 1
    return counts


def extract(path, output):
    with ZipFile(path) as archive:
        stations = select_stations(archive)
        assert len(stations) == len({s["id"] for s in stations}) == 15
        counts = trip_counts(archive, stations)
    save(output / "divvy_stations.json", {
        "archive": ARCHIVE, "station_member": STATIONS, "trip_member": TRIPS, "timezone": "America/Chicago",
        "depot": DEPOT, "stations": stations,
        "selection": "15 nearest to the fixed Loop depot, at least 20 recorded docks, open by 2014-01-01",
    })
    with (output / "divvy_trip_counts.csv").open("w", newline="", encoding="utf-8") as stream:
        writer = csv.writer(stream)
        writer.writerow(["date", "window", "station_id", "departures", "arrivals"])
        writer.writerows([*key, *value] for key, value in sorted(counts.items()))
    print(len(stations), "stations,", len(counts), "station/date/window rows")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("archive", type=Path)
    parser.add_argument("--output", type=Path, default=ROOT/"source")
    args = parser.parse_args()
    extract(args.archive, args.output)
