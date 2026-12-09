"""Extract five additional stations per city and their Q1 2014 trip counts."""

import argparse
import csv
import io
import json
import math
from collections import defaultdict
from datetime import date
from pathlib import Path
from zipfile import ZipFile

from openpyxl import load_workbook


def extract(city, archive, base, output):
    original = {r["id"] for r in base["stations"]}
    depot = base["depot"]
    stations = {}
    flows = defaultdict(lambda: [0, 0])
    with ZipFile(archive) as z:
        if city == "chicago":
            with z.open("Divvy_Stations_2014-Q1Q2.xlsx") as f:
                book = load_workbook(
                    io.BytesIO(f.read()), read_only=True, data_only=True
                )
                rows = iter(book.active.values)
                header = next(rows)
                for row in rows:
                    s = dict(zip(header, row))
                    if s["dpcapacity"] >= 20 and s["online date"].date() <= date(
                        2014, 1, 1
                    ):
                        stations[int(s["id"])] = (s["latitude"], s["longitude"])
                book.close()
        cols = (
            (
                (
                    "start station id",
                    "starttime",
                    "start station latitude",
                    "start station longitude",
                ),
                (
                    "end station id",
                    "stoptime",
                    "end station latitude",
                    "end station longitude",
                ),
            )
            if city == "nyc"
            else (
                ("from_station_id", "starttime", None, None),
                ("to_station_id", "stoptime", None, None),
            )
        )
        files = [
            n
            for n in z.namelist()
            if n.endswith(".csv")
            and not n.startswith("__MACOSX")
            and (
                n.endswith("Divvy_Trips_2014_Q1Q2.csv")
                or any(s in n for s in ("/1_January/", "/2_February/", "/3_March/"))
            )
        ]
        assert len(files) == (3 if city == "nyc" else 1)
        for member in sorted(files):
            with z.open(member) as f:
                for row in csv.DictReader(io.TextIOWrapper(f, encoding="utf-8-sig")):
                    for k, (idcol, timecol, lat, lon) in enumerate(cols):
                        stamp = row[timecol].split(".")[0]
                        day, hour = stamp.split()
                        if "/" in day:
                            m, d, y = map(int, day.split("/"))
                            day = f"{y:04}-{m:02}-{d:02}"
                        if not "2014-01-01" <= day <= "2014-03-31":
                            continue
                        sid = int(row[idcol])
                        if city == "nyc" and day == "2014-01-01":
                            stations.setdefault(sid, (float(row[lat]), float(row[lon])))
                        h = int(hour.split(":")[0])
                        w = (
                            "morning"
                            if 8 <= h < 10
                            else "midday" if 13 <= h < 15 else None
                        )
                        if w:
                            flows[day, w, sid][k] += 1
    bins = defaultdict(list)
    for sid, (lat, lon) in stations.items():
        if sid in original:
            continue
        north = math.radians(lat - depot["latitude"]) * 3960
        east = (
            math.radians(lon - depot["longitude"])
            * 3960
            * math.cos(math.radians(depot["latitude"]))
        )
        r = math.hypot(north, east)
        if 1.7 <= r <= 5.5:
            angle = math.atan2(east, north) % (2 * math.pi)
            bins[int(angle / (2 * math.pi / 5))].append((abs(r - 2.7), sid))
    # Some shore-facing sectors have no docks. Fill from remaining sites while
    # maximizing separation from the already selected peripheral sites.
    chosen = [min(options)[1] for _, options in sorted(bins.items())]
    pool = {sid for options in bins.values() for _, sid in options}

    def separation(sid):
        la, lo = stations[sid]
        return (
            min(
                (la - stations[j][0]) ** 2
                + ((lo - stations[j][1]) * math.cos(math.radians(la))) ** 2
                for j in chosen
            ),
            -sid,
        )

    while len(chosen) < 5:
        chosen.append(max(pool.difference(chosen), key=separation))
    # Combine the nearest additional docks with well-separated peripheral docks.
    from itertools import combinations
    from build_groups import distance

    def point(sid):
        lat, lon = stations[sid]
        return dict(latitude=lat, longitude=lon)

    def miles(a, b):
        return distance(point(a), point(b))

    def depot_order(sid):
        lat, lon = stations[sid]
        north = math.radians(lat - depot["latitude"])
        east = math.radians(lon - depot["longitude"]) * math.cos(
            math.radians(depot["latitude"])
        )
        return math.hypot(north, east), sid

    peripheral = list(max(combinations(chosen, 2), key=lambda pair: miles(*pair)))
    while len(peripheral) < 5 - 2:
        peripheral.append(
            max(
                (s for s in chosen if s not in peripheral),
                key=lambda s: min(miles(s, j) for j in peripheral),
            )
        )
    closest = sorted((s for s in stations if s not in original), key=depot_order)[:2]
    chosen = closest + peripheral
    out = output / f"{city}_additional_stations.json"
    out.write_text(
        json.dumps(
            [
                {"id": i, "latitude": stations[i][0], "longitude": stations[i][1]}
                for i in chosen
            ],
            indent=2,
        )
        + "\n",
        encoding="utf8",
    )
    with (output / f"{city}_additional_counts.csv").open(
        "w", newline="", encoding="utf8"
    ) as f:
        writer = csv.writer(f)
        writer.writerow(("date", "window", "station_id", "departures", "arrivals"))
        writer.writerows([*k, *v] for k, v in sorted(flows.items()) if k[2] in chosen)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("nyc_zip", type=Path)
    p.add_argument("chicago_zip", type=Path)
    p.add_argument("task_root", type=Path)
    p.add_argument("output", type=Path)
    a = p.parse_args()
    a.output.mkdir(exist_ok=True, parents=True)
    for city, z, src in (
        ("nyc", a.nyc_zip, "result/upstream/inputs/data.json"),
        ("chicago", a.chicago_zip, "source/divvy_stations.json"),
    ):
        extract(
            city,
            z,
            json.loads((a.task_root / src).read_text(encoding="utf8")),
            a.output,
        )
