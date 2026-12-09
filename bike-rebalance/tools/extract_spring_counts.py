"""Extract April–May 2014 endpoint counts for the configured twenty stations."""

import argparse
import csv
import io
from collections import defaultdict
from pathlib import Path
from zipfile import ZipFile
from build_groups import ROOT, networks


def extract(region, archive_path, stations, output):
    fields = (
        (("start station id", "starttime"), ("end station id", "stoptime"))
        if region == "nyc"
        else (("from_station_id", "starttime"), ("to_station_id", "stoptime"))
    )
    counts = defaultdict(lambda: [0, 0])
    with ZipFile(archive_path) as archive:
        members = [
            name
            for name in archive.namelist()
            if name.endswith(".csv")
            and not name.startswith("__MACOSX")
            and (
                any(month in name for month in ("/4_April/", "/5_May/"))
                if region == "nyc"
                else name == "Divvy_Trips_2014_Q1Q2.csv"
            )
        ]
        if len(members) != (2 if region == "nyc" else 1):
            raise ValueError(f"Unexpected trip files for {region}: {members}")
        for name in members:
            with archive.open(name) as raw, io.TextIOWrapper(
                raw, encoding="utf-8-sig"
            ) as stream:
                for row in csv.DictReader(stream):
                    for endpoint, (id_field, time_field) in enumerate(fields):
                        sid = int(row[id_field])
                        if sid not in stations:
                            continue
                        day, clock = row[time_field].split()
                        if "/" in day:
                            m, d, y = map(int, day.split("/"))
                            day = f"{y:04}-{m:02}-{d:02}"
                        if not "2014-04-01" <= day <= "2014-05-31":
                            continue
                        hour = int(clock.split(":")[0])
                        window = (
                            "morning"
                            if 8 <= hour < 10
                            else "midday" if 13 <= hour < 15 else None
                        )
                        if window:
                            counts[day, window, sid][endpoint] += 1
    with (output / f"{region}_spring_counts.csv").open(
        "w", encoding="utf-8", newline=""
    ) as stream:
        writer = csv.writer(stream)
        writer.writerow(("date", "window", "station_id", "departures", "arrivals"))
        writer.writerows([*key, *pair] for key, pair in sorted(counts.items()))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("nyc_zip", type=Path)
    parser.add_argument("chicago_zip", type=Path)
    parser.add_argument("--source", type=Path, default=ROOT / "source")
    args = parser.parse_args()
    bases = networks(args.source)
    for city, archive in (("nyc", args.nyc_zip), ("chicago", args.chicago_zip)):
        extract(city, archive, {s["id"] for s in bases[city]["stations"]}, args.source)
