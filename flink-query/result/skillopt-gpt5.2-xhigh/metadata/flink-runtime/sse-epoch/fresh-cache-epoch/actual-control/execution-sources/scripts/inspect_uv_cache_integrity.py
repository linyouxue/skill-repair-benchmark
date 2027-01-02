"""Read-only stdlib UV-cache observation; no install, network, keys or native imports.

inspect_cache(cache) returns metadata/hash evidence. It never writes. Empty input
is only an empty initial state, never proof of an installed package environment.
"""

from pathlib import Path, PurePosixPath
import base64
import csv
import hashlib
import io
import json
import os
import stat


def _hash_file(path, algorithm="sha256"):
    before = path.lstat()
    assert stat.S_ISREG(before.st_mode), "Only regular files are read"
    flags = os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0)
    digest = hashlib.new(algorithm)
    with os.fdopen(os.open(path, flags), "rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    after = path.lstat()
    assert (before.st_ino, before.st_mtime_ns, before.st_size) == (
        after.st_ino,
        after.st_mtime_ns,
        after.st_size,
    ), "Cache changed while hashing"
    return digest.hexdigest()


def inspect_cache(cache):
    """Snapshot a caller-approved cache; do not follow symlinks or infer missing RECORDs."""
    cache = Path(cache).absolute()
    assert not any(p.is_symlink() for p in (cache, *cache.parents)), (
        "Cache ancestry must not be symlinked"
    )
    if not cache.exists():
        return {
            "schema": "UV-cache-RECORD-observation-v1",
            "cache": str(cache),
            "exists": False,
            "empty": True,
            "archive_count": 0,
            "complete": False,
            "installed_environment_proven": False,
        }
    assert cache.is_dir()
    nodes, links = {}, []
    for parent, dirs, files in os.walk(cache, followlinks=False):
        for name in sorted(dirs + files):
            path = Path(parent) / name
            value = path.lstat()
            item = {
                "kind": "symlink"
                if path.is_symlink()
                else "directory"
                if path.is_dir()
                else "file",
                "bytes": value.st_size,
                "mode": stat.S_IMODE(value.st_mode),
                "inode": value.st_ino,
            }
            if path.is_symlink():
                target = os.readlink(path)
                translated = (
                    cache / target[len("/root/.cache/uv/") :]
                    if target.startswith("/root/.cache/uv/")
                    else Path(target)
                    if target.startswith("/")
                    else Path(os.path.normpath(str(path.parent / target)))
                )
                translated = Path(os.path.normpath(str(translated)))
                inside = translated.is_relative_to(cache)
                item.update(
                    link_target=target,
                    lexical_target_inside_cache=inside,
                    lexical_target_relative=translated.relative_to(cache).as_posix()
                    if inside
                    else None,
                )
                links.append({"path": path.relative_to(cache).as_posix(), **item})
            elif stat.S_ISREG(value.st_mode):
                item["sha256"] = _hash_file(path)
            else:
                assert stat.S_ISDIR(value.st_mode), "Device/socket in cache"
            nodes[path.relative_to(cache).as_posix()] = item
    for link in links:
        target = (
            nodes.get(link["lexical_target_relative"], {})
            if link["lexical_target_inside_cache"]
            else {}
        )
        known = target.get("kind") in ("file", "directory")
        link["known_nonlink_target_exists_inside_cache"] = known
        nodes[link["path"]]["known_nonlink_target_exists_inside_cache"] = known
    archives = []
    archive_root = cache / "archive-v0"
    if not archive_root.is_symlink() and archive_root.is_dir():
        for archive in sorted(archive_root.iterdir()):
            issues, checked, rows_count = [], 0, 0
            prefix = archive.relative_to(cache).as_posix()
            if archive.is_symlink() or not archive.is_dir():
                issues.append({"kind": "archive_root_not_regular_directory"})
                infos = []
            else:
                infos = [p for p in archive.iterdir() if p.name.endswith(".dist-info")]
                if not infos:
                    issues.append(
                        {"kind": "no_dist_info_unverified_not_assumed_complete"}
                    )
            for dist in infos:
                if dist.is_symlink() or not dist.is_dir():
                    issues.append(
                        {"kind": "dist_info_not_regular_directory", "path": dist.name}
                    )
                    continue
                for name in ("WHEEL", "METADATA", "RECORD"):
                    rel = (dist / name).relative_to(cache).as_posix()
                    if nodes.get(rel, {}).get("kind") != "file":
                        issues.append(
                            {
                                "kind": "missing_or_nonregular_essential",
                                "path": str((dist / name).relative_to(archive)),
                            }
                        )
                record = dist / "RECORD"
                if (
                    nodes.get(record.relative_to(cache).as_posix(), {}).get("kind")
                    != "file"
                ):
                    continue
                # Its ancestry was walked without following links, and it is a regular file.
                with os.fdopen(
                    os.open(record, os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0)), "rb"
                ) as stream:
                    raw = stream.read()
                assert (
                    hashlib.sha256(raw).hexdigest()
                    == nodes[record.relative_to(cache).as_posix()]["sha256"]
                )
                try:
                    rows = list(csv.reader(io.StringIO(raw.decode("utf-8"))))
                except (UnicodeError, csv.Error):
                    issues.append(
                        {
                            "kind": "malformed_RECORD",
                            "path": str(record.relative_to(archive)),
                        }
                    )
                    continue
                if not rows:
                    issues.append({"kind": "empty_RECORD"})
                seen_rows = set()
                for row in rows:
                    rows_count += 1
                    if len(row) != 3:
                        issues.append({"kind": "malformed_RECORD_row"})
                        continue
                    name, digest, size = row
                    if name in seen_rows:
                        issues.append({"kind": "duplicate_RECORD_path", "path": name})
                    seen_rows.add(name)
                    if name != record.relative_to(archive).as_posix() and (
                        not digest or not size
                    ):
                        issues.append(
                            {"kind": "unhashed_or_unsized_RECORD_target", "path": name}
                        )
                    rel = PurePosixPath(name)
                    if rel.is_absolute() or ".." in rel.parts:
                        issues.append(
                            {
                                "kind": "unsafe_RECORD_path",
                                "path_sha256": hashlib.sha256(
                                    name.encode()
                                ).hexdigest(),
                            }
                        )
                        continue
                    target = archive / name
                    entry = nodes.get(target.relative_to(cache).as_posix(), {})
                    if entry.get("kind") != "file":
                        issues.append(
                            {
                                "kind": "missing_or_nonregular_RECORD_target",
                                "path": name,
                            }
                        )
                        continue
                    if any(
                        p.is_symlink()
                        for p in target.parents
                        if p.is_relative_to(archive)
                    ):
                        issues.append(
                            {"kind": "record_parent_link_not_followed", "path": name}
                        )
                        continue
                    checked += 1
                    if size and (not size.isdecimal() or entry["bytes"] != int(size)):
                        issues.append({"kind": "size_mismatch", "path": name})
                    if digest:
                        parts = digest.split("=", 1)
                        if len(parts) != 2 or parts[0] not in (
                            "sha256",
                            "sha384",
                            "sha512",
                        ):
                            issues.append({"kind": "unsupported_digest", "path": name})
                            continue
                        hex_value = (
                            entry["sha256"]
                            if parts[0] == "sha256"
                            else _hash_file(target, parts[0])
                        )
                        actual = (
                            base64.urlsafe_b64encode(bytes.fromhex(hex_value))
                            .rstrip(b"=")
                            .decode()
                        )
                        if actual != parts[1]:
                            issues.append({"kind": "hash_mismatch", "path": name})
                required_rows = {
                    (dist / name).relative_to(archive).as_posix()
                    for name in ("WHEEL", "METADATA", "RECORD")
                }
                for missing in sorted(required_rows - seen_rows):
                    issues.append(
                        {"kind": "essential_not_declared_in_RECORD", "path": missing}
                    )
            refs = [
                link
                for link in links
                if "archive-v0/" + archive.name in link["link_target"]
            ]
            archives.append(
                {
                    "archive": prefix,
                    "dist_info_directories": [p.name for p in infos],
                    "record_rows": rows_count,
                    "checked_regular_targets": checked,
                    "complete": not issues,
                    "issues": issues,
                    "symlink_references": refs,
                }
            )
    broken = [a for a in archives if not a["complete"]]
    complete = (
        bool(archives)
        and not broken
        and all(
            link["lexical_target_inside_cache"]
            and link["known_nonlink_target_exists_inside_cache"]
            for link in links
        )
    )
    return {
        "schema": "UV-cache-RECORD-observation-v1",
        "cache": str(cache),
        "exists": True,
        "empty": not nodes,
        "archive_count": len(archives),
        "complete_archives": len(archives) - len(broken),
        "incomplete_or_unverified_archives": len(broken),
        "all_archives_have_complete_RECORD_evidence": bool(archives) and not broken,
        "all_symlink_targets_lexically_inside_cache": all(
            link["lexical_target_inside_cache"] for link in links
        ),
        "all_symlink_targets_are_known_nonlink_nodes_inside_cache": all(
            link["known_nonlink_target_exists_inside_cache"] for link in links
        ),
        "symlink_count": len(links),
        "archives": archives,
        "nodes": nodes,
        "regular_file_bytes": sum(
            n["bytes"] for n in nodes.values() if n["kind"] == "file"
        ),
        "manifest_sha256": hashlib.sha256(
            json.dumps(nodes, sort_keys=True, separators=(",", ":")).encode()
        ).hexdigest(),
        "complete": complete,
        "installed_environment_proven": False,
        "scope": "Every cached archive is individually checked; missing metadata is unverified, never presumed complete. HTTP/source bytes are not exported. Native171/import proof remains separate.",
    }
