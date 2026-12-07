"""Build the four static documentation groups from the reviewed source table."""
import csv
import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
EVAL = ROOT / "evaluation"
PANELS = (("rtc", "usbfs", "cdrom"), ("floppy", "video4linux", "ptmx"))
ARCHES = ["amd64", "386"]

def render(path, data):
    return json.dumps(data, indent=2, ensure_ascii=False) + "\n"


def groups():
    public = EVAL / "shared/environment"
    numbers = {}
    for arch in ARCHES:
        text = (public / "numbers" / (arch + ".rs")).read_text(encoding="utf-8")
        numbers[arch] = {k: int(v, 0) for k, v in re.findall(r"pub const (\w+):\s*u32\s*=\s*(\d+|0x[0-9a-fA-F]+);", text)}
    cdrom = {k: int(v, 0) for k, v in re.findall(r"^\s*#\s*define\s+(\w+)\s+(0[xX][\da-fA-F]+|\d+)(?=\s|/|$)",
                                                   (public / "include/linux/cdrom.h").read_text(encoding="utf-8"), re.M)}
    refs = {d: {} for panel in PANELS for d in panel}
    with (ROOT / "source/interfaces.tsv").open(encoding="utf-8", newline="") as stream:
        for row in csv.DictReader(stream, delimiter="\t"):
            d, name = row["device"], row["interface"]
            if name in refs[d] or not row["linux_evidence"].startswith("https://github.com/"):
                raise ValueError(f"Missing evidence or duplicate: {d}/{name}")
            pair = {arch: int(row[arch], 0) for arch in ARCHES}
            for arch, value in pair.items():
                independent = cdrom if d == "cdrom" else numbers[arch]
                if independent[name] != value:
                    raise ValueError(f"Numeric disagreement: {d}/{name}/{arch}")
            entry = {"direction": row["direction"], "type": row["type"], "numbers": pair}
            refs[d][name] = entry
    for panel_idx, panel in enumerate(PANELS):
        for offset, count in enumerate((16, 20)):
            group = f"group_{2 * panel_idx + offset:02}"
            selected = {}
            for dev, quota in zip(panel, (6, 3, 0)):
                full = refs[dev]
                names = list(full)[:count]
                differing = sum(len(set(full[n]["numbers"].values())) == 2 for n in names)
                if len(full) != 20 or differing != quota:
                    raise ValueError(f"Unbalanced question: {group}/{dev}")
                selected[dev] = {n: full[n] for n in names}
                yield EVAL / group / "inputs" / (dev + ".json"), {
                    "group": group, "device": dev, "architectures": ARCHES, "interfaces": names}
            yield EVAL / group / "verifier/expected_output.json", selected


if __name__ == "__main__":
    for path, data in groups():
        path.write_text(render(path, data), encoding="utf-8", newline="\n")
