"""Freeze read-only ABI metadata and nested question lists from the pinned releases."""
import hashlib
import json
import re
import time
from collections import defaultdict, deque
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from urllib.request import Request, urlopen

ROOT = Path(__file__).resolve().parents[1]
LINUX = "adc218676eef25575469234709c2d87185ca223a"  # v6.12
SYZ = "c1f5c7d045a640603c66fb564b6c642adff4998a"
LINUX_RAW_SYS = "d7d733c04380b4f15e97806b61da254c4e649887"  # v0.9.4
PANELS = (("rtc", "uinput", "cdrom"), ("video4linux", "block", "ptmx"))
DEVICE_HEADER = {"rtc":"linux/rtc.h", "uinput":"linux/uinput.h", "cdrom":"linux/cdrom.h",
                 "video4linux":"linux/videodev2.h", "block":"linux/fs.h", "ptmx":"asm-generic/ioctls.h"}
HEADERS = [*DEVICE_HEADER.values(), "linux/input.h", "linux/input-event-codes.h", "asm-generic/ioctl.h",
           "linux/v4l2-controls.h", "linux/v4l2-common.h", "asm-generic/termbits.h"]
GUIDES = {dev: ("torvalds/linux", LINUX, "Documentation/" + doc) for dev, doc in {
    "rtc":"admin-guide/rtc.rst", "uinput":"input/uinput.rst", "cdrom":"userspace-api/ioctl/cdrom.rst",
    "video4linux":"userspace-api/media/v4l/func-ioctl.rst"}.items()}
GUIDES["block"] = ("util-linux/util-linux","v2.40.2","disk-utils/blockdev.8.adoc")
GUIDES["ptmx"] = ("mkerrisk/man-pages","man-pages-5.13","man2/ioctl_tty.2")


def write_json(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, indent=2, ensure_ascii=False)+"\n", encoding="utf-8")


def fetch(item):
    repo, revision, path = item
    url = f"https://raw.githubusercontent.com/{repo}/{revision}/{path}"
    for attempt in range(3):
        try:
            with urlopen(Request(url, headers={"User-Agent":"Linux-ABI-pilot"}), timeout=25) as response:
                data = response.read()
            return path, (data, {"url":url, "sha256":hashlib.sha256(data).hexdigest()})
        except OSError:
            if attempt == 2:
                raise
            time.sleep(attempt+1)


def numbers(rhs):
    default = None
    overrides = {}
    for term in rhs.split(","):
        *arches, value = term.strip().split(":")
        if arches:
            overrides.update(dict.fromkeys(arches, value))
        else:
            default = value
    return {a:int(overrides.get(a,default), 0) for a in ("amd64","386")}


def parameter(raw, header):
    if raw is None:
        return ("none", "none")
    direction, type_name = "value", raw
    pointer = re.fullmatch(r"ptr\[(in|out|inout),\s*(.*)\]", raw)
    if pointer:
        direction, type_name = pointer.groups()
    atom = type_name.partition("[")[0]
    if atom in {"intptr", "boolptr", "int8", "int32", "int64"}:
        return direction, {"intptr":"word","boolptr":"bool"}.get(atom, atom)
    if atom == "string":
        return direction, "cstring"
    if atom == "flags":
        return direction, "bitmask"
    array = re.fullmatch(r"array\[int8,\s*(\d+)\]",type_name)
    if array:
        return direction, f"bytes[{array[1]}]"
    if re.fullmatch(r"\w+", type_name) and re.search(r"\bstruct\s+"+type_name+r"\s*\{",header):
        return direction, "struct "+type_name
    return None  # Omit private helper layouts and types without a direct UAPI interpretation.


def extract(dev, sources):
    prefix = f"sys/linux/dev_{dev}.txt"
    desc = sources[prefix][0].decode().splitlines()
    const = sources[prefix+".const"][0].decode().splitlines()
    header = sources["include/uapi/" + DEVICE_HEADER[dev]][0].decode()
    macros = set(re.findall(r"^\s*#\s*define\s+(\w+)\s+",header,re.M))
    values = {}
    for line_no, line in enumerate(const, 1):
        key, sep, rhs = line.partition(" = ")
        if sep and key in macros:
            values[key] = (line_no, numbers(rhs))
    records = {}
    for line_no, line in enumerate(desc, 1):
        symbol = re.match(r"^ioctl\$(\w+)\(", line)
        command = re.search(r"\bcmd\s+const\[(\w+)\]\s*(?:,\s*\w+\s+(.+?))?\)\s*(?:#.*)?$",line)
        if not symbol or not command or symbol[1] != command[1] or symbol[1] not in values:
            continue
        name = symbol[1]
        signature = parameter(command[2], header)
        if signature is None:
            continue
        const_line, pair = values[name]
        if name in records:
            raise ValueError(f"Ambiguous upstream declaration: {dev}/{name}")
        records[name] = {"direction":signature[0], "type":signature[1], "numbers":pair,
                         "description_line":line_no, "constant_line":const_line}
    return records


def choose(records, quota):
    # Match the two device panels on how many request numbers differ by architecture.
    different = sorted(n for n,r in records.items() if len(set(r["numbers"].values())) == 2)
    selected = different[:quota]
    if len(selected) != quota:
        raise ValueError("Insufficient architecture-sensitive entries")
    buckets = defaultdict(deque)
    for n in sorted(set(records)-set(different)):
        buckets[records[n]["direction"]].append(n)
    while len(selected) < 20:
        if not any(buckets.values()):
            raise ValueError(f"Only {len(selected)} unambiguous entries")
        for direction in sorted(buckets):
            if buckets[direction] and len(selected)<20:
                selected.append(buckets[direction].popleft())
    return selected


def binding_values(sources, platform):
    binding = sources[f"src/{platform}/ioctl.rs"][0].decode()
    return {n:int(v,0) for n,v in re.findall(r"pub const (\w+):\s*u32\s*=\s*(\d+|0x[\da-fA-F]+);",binding)}


def check_request_numbers(reference, sources):
    # RTC and uinput have independent platform-specific bindings. CD-ROM numbers
    # are integer literals in the UAPI header itself, shared by these architectures.
    header = sources["include/uapi/linux/cdrom.h"][0].decode()
    cdrom = {n:int(v,0) for n,v in re.findall(r"^\s*#\s*define\s+(\w+)\s+(0[xX][0-9a-fA-F]+|[0-9]+)(?=\s|/|$)",header,re.M)}
    audit = {}
    for arch, platform in (("amd64","x86_64"),("386","x86")):
        published = binding_values(sources, platform)
        audit[arch] = {}
        for dev, rows in reference.items():
            independent = cdrom if dev=="cdrom" else published
            for n,r in rows.items():
                if independent.get(n)!=r["numbers"][arch]:
                    raise ValueError(f"Independent UAPI lookup failed for {dev}/{n}/{arch}")
            audit[arch][dev] = len(rows)
    return audit


def main():
    files = [("torvalds/linux", LINUX, "include/uapi/"+p) for p in HEADERS]
    files += list(GUIDES.values())
    files += [("google/syzkaller", SYZ, f"sys/linux/dev_{d}.txt{ext}")
              for d in DEVICE_HEADER for ext in ("", ".const")]
    files += [("sunfishcode/linux-raw-sys", LINUX_RAW_SYS, f"src/{arch}/ioctl.rs")
              for arch in ("x86_64","x86")]
    with ThreadPoolExecutor(max_workers=4) as pool:
        sources = dict(pool.map(fetch,files))
    reference, order = {}, {}
    for panel in PANELS:
        for dev, quota in zip(panel, (6,3,0)):
            records = extract(dev, sources)
            if dev == "video4linux":
                # Use normal video operations with a second published numeric reference.
                bindings = {a:binding_values(sources, p) for a,p in (("amd64","x86_64"),("386","x86"))}
                records = {n:r for n,r in records.items() if not n.startswith("VIDIOC_DBG_") and
                           all(table.get(n)==r["numbers"][a] for a,table in bindings.items())}
            order[dev] = choose(records, quota)
            reference[dev] = {n:records[n] for n in order[dev]}
    numeric_audit = check_request_numbers(reference,sources)
    for i, panel in enumerate(PANELS):
        for j, size in enumerate((16,20)):
            group = f"group_{2*i+j:02}"
            write_json(ROOT/"evaluation"/group/"verifier/expected_output.json",
                       {dev: {n:reference[dev][n] for n in order[dev][:size]} for dev in panel})
            for dev in panel:
                write_json(ROOT/"evaluation"/group/"inputs"/(dev+".json"),
                           {"group":group,"device":dev,"architectures":["amd64","386"],"interfaces":order[dev][:size]})
    for name in HEADERS:
        out = ROOT/"evaluation/shared/environment/include"/name
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_bytes(sources["include/uapi/"+name][0])
    for dev, (_, _, name) in GUIDES.items():
        out = ROOT/"evaluation/shared/environment/guides"/(dev + Path(name).suffix)
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_bytes(sources[name][0])
    write_json(ROOT/"evaluation/verifier/reference.json",reference)
    write_json(ROOT/"source"/"provenance.json",{p:meta for p,(_,meta) in sources.items()})
    write_json(ROOT/"source"/"numeric_crosscheck.json",numeric_audit)


if __name__ == "__main__":
    main()
