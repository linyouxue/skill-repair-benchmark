"""Materialize wheels from a trusted CI package-response cache tar archive."""

import argparse
import shutil
import tarfile
import zipfile
from pathlib import Path
from urllib.parse import unquote


def materialize(archive, wheelhouse):
    if not wheelhouse.is_dir() or any(wheelhouse.iterdir()):
        raise ValueError("wheelhouse must be an existing empty directory")

    names = set()
    with tarfile.open(archive, mode="r|*") as cached:
        for member in cached:
            key = Path(member.name).name
            if not member.isfile() or not key.startswith("pythonhosted%2Fpackages%2F"):
                continue
            # Cache keys: <encoded URL path>_<encoded Accept header>.
            filename = unquote(key.rsplit("_", 1)[0]).rsplit("/", 1)[-1]
            if key.endswith(".headers") or not filename.endswith(".whl"):
                continue
            if filename in names:
                continue
            target = wheelhouse / filename
            with cached.extractfile(member) as source, target.open("xb") as dest:
                shutil.copyfileobj(source, dest)
            if not zipfile.is_zipfile(target):
                target.unlink()
                continue
            names.add(filename)

    if not names:
        raise ValueError("no wheel payloads found in the cache archive")
    return len(names)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("archive", type=Path)
    parser.add_argument("wheelhouse", type=Path)
    args = parser.parse_args()
    try:
        count = materialize(args.archive, args.wheelhouse)
    except (ValueError, OSError, tarfile.TarError) as exc:
        parser.exit(1, "{}\n".format(exc))
    print("Wrote {} cached wheels to {}".format(count, args.wheelhouse))


if __name__ == "__main__":
    main()
