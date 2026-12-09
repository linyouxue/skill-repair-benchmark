"""Freeze station-level endpoint counts from the first quarter of 2014."""
import csv
import io
import json
import struct
import sys
import zlib
from collections import defaultdict
from pathlib import Path
from zipfile import ZipFile

import requests

ROOT = Path(__file__).resolve().parents[1]
URL = "https://s3.amazonaws.com/tripdata/2014-citibike-tripdata.zip"


def read_range(start, end):
    interval = f"{start}-{end}"
    response = requests.get(URL, headers={"Range": "bytes=" + interval},
                            params={"part": interval}, timeout=90)
    response.raise_for_status()
    if response.status_code != 206:
        raise ValueError("The archive server must support byte ranges")
    return response


def months():
    if len(sys.argv) == 2:
        with ZipFile(sys.argv[1]) as archive:
            for entry in archive.infolist():
                if selected(entry.filename):
                    yield entry.filename, archive.read(entry)
        return
    tail = read_range("", "65536")
    offset = int(tail.headers["Content-Range"].split()[1].split("-")[0])
    with ZipFile(io.BytesIO(tail.content)) as directory:
        for entry in directory.infolist():
            if not selected(entry.filename):
                continue
            pos = offset + entry.header_offset
            data = read_range(pos, pos + 2048 + entry.compress_size).content
            if data[:4] != b"PK\x03\x04":
                raise ValueError("Bad ZIP local header")
            name_len, extra_len = struct.unpack_from("<HH", data, 26)
            start = 30 + name_len + extra_len
            content = zlib.decompress(data[start:start + entry.compress_size], -15)
            if zlib.crc32(content) != entry.CRC:
                raise ValueError("ZIP member checksum mismatch")
            yield entry.filename, content


def selected(name):
    return not name.startswith("__MACOSX") and name.endswith(".csv") and (
        any(month in name for month in ("/1_January/", "/2_February/", "/3_March/")))


def main():
    stations = json.loads((ROOT / "result/upstream/inputs/data.json").read_text())["stations"]
    ids = {str(station["id"]) for station in stations}
    counts = defaultdict(lambda: [0, 0])
    members = []
    for member, raw in months():
        members.append(member)
        for row in csv.DictReader(io.TextIOWrapper(io.BytesIO(raw), encoding="utf-8-sig")):
            for index, (sid, stamp) in enumerate((("start station id", "starttime"), ("end station id", "stoptime"))):
                if row[sid] not in ids:
                    continue
                moment = row[stamp].strip().split(".")[0]
                if "/" in moment:
                    date, time = moment.split()
                    month, day, year = map(int, date.split("/"))
                    date = f"{year:04}-{month:02}-{day:02}"
                else:
                    date, time = moment.split()
                hour = int(time.split(":")[0])
                window = "morning" if 8 <= hour < 10 else "midday" if 13 <= hour < 15 else None
                if window and "2014-01-01" <= date <= "2014-03-31":
                    counts[date, window, int(row[sid])][index] += 1
    if len(members) != 3:
        raise ValueError(members)
    path = ROOT / "source"
    path.mkdir(exist_ok=True)
    with (path / "trip_counts.csv").open("w", newline="", encoding="utf-8") as stream:
        writer = csv.writer(stream)
        writer.writerow(["date", "window", "station_id", "departures", "arrivals"])
        writer.writerows([*key, *value] for key, value in sorted(counts.items()))
    print(members, len(counts))


if __name__ == "__main__":
    main()
