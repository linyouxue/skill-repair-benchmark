"""Select and export four event-disjoint subsets of the archived CEED release."""

import argparse
import csv
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from hashlib import file_digest
import json
from math import asin, cos, radians, sin, sqrt
from pathlib import Path
import random

from huggingface_hub import hf_hub_download
import numpy as np
import pyarrow.parquet as pq
from scipy.signal import resample_poly

REPO = "AI4EPS/CEED"
REVISION = "3676395a1aea2ba454c44af00e11704cdc557564"
YEAR = 2024
SEED = 20241205
COUNT = 100
SAMPLES = 12000
ARCHIVES = ("ncedc", "scedc")
GROUPS = ("group_00", "group_01", "group_02", "group_03")
SAMPLE_RATES = dict(zip(GROUPS, (100, 100, 50, 50)))
PINNED_SHARDS = {
    ("ncedc", 0): "f855c4afdafe002c9d889499bce35a317b95fd3ad61eb4ad87a9ad1201cc7388",
    ("scedc", 0): "d68bf4f1aae1dc3293edd14c90a81669c7ee28b58fbb43abc81d12134bfa8697",
}
INDEX_COLUMNS = (
    "event_id", "event_time", "event_latitude", "event_longitude", "event_type",
    "network", "station", "location", "instrument", "component", "unit", "snr",
    "coverage", "distance_km", "begin_time", "p_phase_time", "s_phase_time",
    "p_phase_index", "s_phase_index", "p_phase_evaluation_mode", "s_phase_evaluation_mode",
    "shard_id", "row_in_shard",
)
IDENTITY = ("event_id", "network", "station", "location", "instrument", "begin_time",
            "p_phase_index", "s_phase_index", "p_phase_time", "s_phase_time",
            "p_phase_evaluation_mode", "s_phase_evaluation_mode")


def download(archive, name, cache):
    relative = f"{archive}/{YEAR}/{name}"
    local = cache / relative
    if local.is_file():
        return local
    return Path(hf_hub_download(REPO, relative, repo_type="dataset", revision=REVISION, local_dir=cache))


def event_key(row):
    return (datetime.fromisoformat(row["event_time"]), row["event_latitude"], row["event_longitude"])


def distance_km(a, b):
    lat_a, lat_b = radians(a[1]), radians(b[1])
    h = sin((lat_b - lat_a) / 2)**2 + cos(lat_a) * cos(lat_b) * sin(radians(b[2] - a[2]) / 2)**2
    return 12742 * asin(sqrt(min(1, h)))


def close_pairs(left, right):
    """Flag likely event duplicates, with a deliberately broad catalogue-match window."""
    ordered = sorted(right.items(), key=lambda item: item[1][0])
    first = 0
    for key, a in sorted(left.items(), key=lambda item: item[1][0]):
        while first < len(ordered) and (ordered[first][1][0] - a[0]).total_seconds() < -60:
            first += 1
        for index in range(first, len(ordered)):
            other, b = ordered[index]
            if (b[0] - a[0]).total_seconds() > 60:
                break
            if distance_km(a, b) <= 30:
                yield key, other


def eligible(row):
    p, s = row["p_phase_index"], row["s_phase_index"]
    return (row["event_type"] == "earthquake" and row["component"] == "ENZ"
            and row["unit"] == "micro m/s" and (row["coverage"] or 0) >= 0.99
            and row["p_phase_evaluation_mode"] == row["s_phase_evaluation_mode"] == "manual"
            and p is not None and s is not None and 0 <= p < s < SAMPLES
            and row["distance_km"] is not None and 5 <= row["distance_km"] <= 80
            and row["snr"] is not None and np.isfinite(row["snr"]) and row["snr"] >= 3)


def stratum(row):
    return (int(np.digitize(row["distance_km"], (15, 30, 50))),
            int(np.digitize(row["snr"], (6, 12, 25))))


def select(rows, excluded):
    candidates = {archive: [row for row in rows[archive]
                            if row["event_id"] not in excluded[archive] and eligible(row)]
                  for archive in ARCHIVES}
    # Add shard prefixes only until there are enough matched quartets. Within a
    # prefix, choose one station per event before assigning the matched batches.
    max_shards = max(row["shard_id"] for records in candidates.values() for row in records) + 1
    for limit in range(1, max_shards + 1):
        rng = random.Random(SEED)
        by_bin = {}
        for archive in ARCHIVES:
            in_prefix = [row for row in candidates[archive] if row["shard_id"] < limit]
            rng.shuffle(in_prefix)
            by_bin[archive] = defaultdict(list)
            used = set()
            for row in in_prefix:
                if row["event_id"] not in used:
                    used.add(row["event_id"])
                    by_bin[archive][stratum(row)].append(row)
        quartets = []
        north, south = (by_bin[archive] for archive in ARCHIVES)
        for bucket in sorted(north.keys() & south.keys()):
            for offset in range(0, min(len(north[bucket]), len(south[bucket])) - 1, 2):
                quartets.append((north[bucket][offset], south[bucket][offset],
                                 north[bucket][offset + 1], south[bucket][offset + 1]))
        print(f"First {limit} shard(s) per archive: {len(quartets)} matched sets", flush=True)
        if len(quartets) >= COUNT:
            rng.shuffle(quartets)
            selected = {group: list(records) for group, records in zip(GROUPS, zip(*quartets[:COUNT]))}
            for group in GROUPS:
                rng.shuffle(selected[group])
            return selected, limit
    raise ValueError("Insufficient event-disjoint records with matched distance and SNR bins")


def read_train(training):
    records = {}
    for path in (training / "environment/data").glob("*.npz"):
        with np.load(path, allow_pickle=False) as trace:
            assert trace["data"].shape == (SAMPLES, 3) and abs(float(trace["dt"]) - 0.01) < 1e-8
            records[path.name] = (datetime.fromisoformat(str(trace["event_time"].item())),
                                  float(trace["event_latitude"]), float(trace["event_longitude"]))
    if len(records) != 100:
        raise ValueError(f"Expected 100 original training traces, found {len(records)}")
    return records


def plan(cache, training):
    with ThreadPoolExecutor(len(ARCHIVES)) as pool:
        files = list(pool.map(lambda archive: download(archive, "index.parquet", cache), ARCHIVES))
    rows = {archive: pq.read_table(path, columns=list(INDEX_COLUMNS)).to_pylist()
            for archive, path in zip(ARCHIVES, files)}
    events = {archive: {row["event_id"]: event_key(row) for row in records}
              for archive, records in rows.items()}
    train = read_train(training)
    duplicates = list(close_pairs(events["ncedc"], events["scedc"]))
    excluded = {archive: {pair[i] for pair in duplicates} for i, archive in enumerate(ARCHIVES)}
    train_overlap = 0
    for archive in ARCHIVES:
        overlap = {key for key, _ in close_pairs(events[archive], train)}
        excluded[archive].update(overlap)
        train_overlap += len(overlap)
    selected, limit = select(rows, excluded)
    info = {"revision": REVISION, "year": YEAR, "seed": SEED, "shard_prefix_size": limit,
            "catalogue_duplicate_pairs_excluded": len(duplicates), "train_event_matches_excluded": train_overlap,
            "duplicate_window_seconds": 60, "duplicate_distance_km": 30,
            "train_first_event": min(value[0] for value in train.values()).isoformat(),
            "train_last_event": max(value[0] for value in train.values()).isoformat(),
            "distance_bin_edges_km": [5, 15, 30, 50, 80], "snr_bin_edges": [3, 6, 12, 25]}
    return selected, info


def fetch_shard(key, jobs, cache, output):
    archive, shard = key
    path = download(archive, f"{shard:04}.parquet", cache)
    with path.open("rb") as stream:
        digest = file_digest(stream, "sha256").hexdigest()
    if key in PINNED_SHARDS and digest != PINNED_SHARDS[key]:
        raise ValueError(f"Digest differs from the archived CEED shard: {archive}/{shard:04}.parquet")
    print(f"Extracting {len(jobs)} records from {archive}/{YEAR}/{shard:04}.parquet", flush=True)
    parquet = pq.ParquetFile(path)
    first = 0
    jobs = sorted(jobs, key=lambda job: job[2]["row_in_shard"])
    cursor = 0
    for rg in range(parquet.num_row_groups):
        end = first + parquet.metadata.row_group(rg).num_rows
        stop = cursor
        while stop < len(jobs) and jobs[stop][2]["row_in_shard"] < end:
            stop += 1
        if stop > cursor:
            table = parquet.read_row_group(rg, columns=["waveform", *IDENTITY])
            for group, filename, row in jobs[cursor:stop]:
                index = row["row_in_shard"] - first
                if any(table[k][index].as_py() != row[k] for k in IDENTITY):
                    raise ValueError(f"Shard/index mismatch for {archive}/{shard}:{row['row_in_shard']}")
                array = np.asarray(table["waveform"][index].as_py(), dtype=np.float32)
                if array.shape != (3, 12288) or not np.isfinite(array).all() or not np.ptp(array, axis=1).all():
                    raise ValueError(f"Invalid ENZ waveform for {archive}/{shard}:{row['row_in_shard']}")
                data = (array[:, :SAMPLES].T * np.float32(1e-6)).copy(order="C")
                rate = SAMPLE_RATES[group]
                if rate == 50:
                    data = resample_poly(data, 1, 2, axis=0)
                channels = ",".join(row["instrument"] + channel for channel in "ENZ")
                np.savez_compressed(output / group / "inputs/data" / filename,
                                    data=data, dt=1 / rate, channels=channels, unit="m/s")
            cursor = stop
        first = end
    if cursor != len(jobs):
        raise ValueError(f"Some selected row offsets were missing from {path}")
    return f"{archive}/{YEAR}/{shard:04}.parquet", digest


def write_csv(path, rows, fields):
    with path.open("w", encoding="utf-8", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=fields, extrasaction="ignore")
        writer.writeheader()
        writer.writerows(rows)


def build(selected, info, cache, output):
    tasks = defaultdict(list)
    provenance = []
    for group, records in selected.items():
        archive = ARCHIVES[int(group[-1]) % 2]
        folder = output / group
        (folder / "inputs/data").mkdir(parents=True, exist_ok=True)
        (folder / "verifier").mkdir(exist_ok=True)
        labels = []
        for number, row in enumerate(records, 1):
            name = f"trace_{number:03}.npz"
            tasks[archive, row["shard_id"]].append((group, name, row))
            for phase in ("p", "s"):
                index = row[f"{phase}_phase_index"]
                label_time = datetime.fromisoformat(row[f"{phase}_phase_time"])
                offset = (label_time - datetime.fromisoformat(row["begin_time"])).total_seconds()
                if abs(index / 100 - offset) > 0.011:
                    raise ValueError(f"Inconsistent CEED pick index and timestamp: {row['event_id']}, {phase}")
                labels.append({"file_name": name, "phase": phase.upper(), "pick_idx": index})
            provenance.append(dict(row, group=group, archive=archive, file_name=name))
        write_csv(folder / "verifier/labels.csv", labels, ("file_name", "phase", "pick_idx"))
    with ThreadPoolExecutor(min(4, len(tasks))) as pool:
        work = [pool.submit(fetch_shard, key, jobs, cache, output) for key, jobs in tasks.items()]
        source_digests = dict(task.result() for task in work)
    source = output.parent / "source"
    source.mkdir(exist_ok=True)
    write_csv(source / "provenance.csv", provenance, ("group", "archive", "file_name", *INDEX_COLUMNS))
    groups = {group: {"archive": ARCHIVES[int(group[-1]) % 2], "events": len(records),
                      "waveforms": len(records), "gt_items": 2 * len(records),
                      "sample_rate_hz": SAMPLE_RATES[group],
                      "date_min": min(row["event_time"] for row in records)[:10],
                      "date_max": max(row["event_time"] for row in records)[:10]}
              for group, records in selected.items()}
    manifest = dict(info, source=REPO, source_shard_sha256=source_digests, source_sample_rate_hz=100,
                    window_seconds=120, groups=groups)
    (source / "snapshot.json").write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cache", type=Path, required=True)
    parser.add_argument("--training", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--plan-only", action="store_true")
    args = parser.parse_args()
    selected, info = plan(args.cache, args.training)
    print(json.dumps(info), flush=True)
    if not args.plan_only:
        build(selected, info, args.cache, args.output)
