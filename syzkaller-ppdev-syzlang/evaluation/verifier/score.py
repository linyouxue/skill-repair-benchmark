"""Score the two static ABI inventory files for one device or a complete group."""
import argparse
import json
import re
from pathlib import Path
import read_submission

ROOT = Path(__file__).resolve().parents[1]
GROUPS = tuple(f"group_{i:02}" for i in range(4))
DIRECTION = {"none":"none","no argument":"none","value":"value","by value":"value",
             "in":"in","input":"in","out":"out","output":"out","inout":"inout","in/out":"inout"}
ARCH = {"amd64":"amd64","x86_64":"amd64","386":"386","i386":"386"}
# These Linux UAPI outputs carry status or capability bits in a 32-bit word.
MASK32_OUTPUTS = {"RTC_VL_READ", "USBDEVFS_GET_CAPABILITIES"}
TYPE = {"none":"none","void":"none","word":"word","intptr":"word","bool":"bool",
        "boolean":"bool","cstring":"cstring","nul-terminated string":"cstring",
        "bitmask":"bitmask","flag mask":"bitmask",
        **{s:t for t,n in (("int8",8),("int16",16),("int32",32),("int64",64))
           for s in (t,f"bits{n}")}}


def load(path):
    return json.loads(path.read_text(encoding="utf-8-sig"))


def clean(value):
    return " ".join(value.split()) if isinstance(value,str) else ""


def parameter_type(text, aliases):
    text = clean(text)
    visited = set()
    while text.startswith("@"):
        if text in visited or text not in aliases:
            return None
        visited.add(text)
        text = clean(aliases[text])
    if text in TYPE:
        return TYPE[text]
    if text in read_submission.TYPED_FLAGS:
        return text
    size = re.fullmatch(r"(?:bytes|byte)\s*\[\s*([0-9]{1,5})\s*\]",text)
    if size:
        return f"bytes[{int(size[1])}]"
    record = re.fullmatch(r"(?:struct )?([A-Za-z_][A-Za-z0-9_]*)",text)
    return "struct "+record[1] if record else None


def uint32(value):
    if type(value) is int:
        return value if 0 <= value <= 0xffffffff else None
    text = clean(value)
    if re.fullmatch(r"0[xX][0-9a-fA-F]+",text):
        digits = text[2:].lstrip("0") or "0"
        return int(digits,16) if len(digits)<=8 else None
    if re.fullmatch(r"[0-9]+",text):
        digits = text.lstrip("0") or "0"
        if len(digits)<=10 and int(digits)<=0xffffffff:
            return int(digits)
    return None


def index_rows(rows, key_of):
    index = {}
    if isinstance(rows,list):
        for row in rows:
            if isinstance(row,dict):
                key = key_of(row)
                # A repeated answer is ambiguous even when its two values happen to agree.
                index[key] = None if key in index else row
    return index


def grade_case(ref, question, declarations, constants):
    declarations = declarations if isinstance(declarations,dict) else {}
    aliases = declarations.get("type_aliases",{})
    aliases = aliases if isinstance(aliases,dict) else {}
    declared = index_rows(declarations.get("interfaces"), lambda r:clean(r.get("name")))
    values = index_rows(constants,lambda r:(clean(r.get("name")),ARCH.get(clean(r.get("arch")))))
    items = []
    for name in question["interfaces"]:
        gt = ref[name]
        row = declared.get(name) or {}
        want = [gt["direction"],gt["type"]]
        got = [DIRECTION.get(clean(row.get("direction"))),parameter_type(row.get("type"),aliases)]
        type_hit = (got[1] == want[1]
                    or (want[1] == "bitmask" and got[1] in read_submission.TYPED_FLAGS)
                    or (name in MASK32_OUTPUTS and want == ["out", "int32"] and got[1] == "flags[int32]"))
        items.append({"name":name,"field":"declaration","expected":want,"actual":got,
                      "hit":got[0] == want[0] and type_hit})
        # Equal GT values form one scoring item, but require an answer on each requested architecture.
        by_value = {}
        for arch in question["architectures"]:
            by_value.setdefault(gt["numbers"][arch], []).append(arch)
        for expected, arches in by_value.items():
            actual = {a:uint32((values.get((name,a)) or {}).get("value")) for a in arches}
            items.append({"name":name,"field":"number","architectures":arches,"expected":expected,
                          "actual":actual,"hit":all(v==expected for v in actual.values())})
    return items


def summarize(items):
    correct = sum(row["hit"] for row in items)
    return {"correct":correct,"total":len(items),"accuracy":correct/len(items)}


def read_case(question, reference, folder):
    filename = "dev_" + question["device"] + ".txt"
    declarations = read_submission.declarations(folder / filename)
    constants = read_submission.constants(folder / (filename + ".const"), question["architectures"])
    return grade_case(reference, question, declarations, constants)


def group_devices(group):
    if group not in GROUPS:
        raise ValueError(f"Unknown group: {group}")
    return tuple(sorted(p.stem for p in (ROOT/group/"inputs").glob("*.json")))


def grade(group, answers, devices=None):
    allowed = group_devices(group)
    devices = allowed if devices is None else devices
    if not devices or not set(devices).issubset(allowed):
        raise ValueError(f"{group} expects one or more of {allowed}")
    reference = load(ROOT/group/"verifier"/"expected_output.json")
    all_items, cases = [], {}
    for dev in devices:
        question = load(ROOT/group/"inputs"/(dev+".json"))
        folder = answers/dev
        items = read_case(question,reference[dev],folder)
        cases[dev] = summarize(items)
        all_items.extend({"device":dev,**item} for item in items)
    return {"group":group,**summarize(all_items),"devices":cases}, all_items


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--group", choices=GROUPS, help="Score a directory with one subdirectory per device")
    parser.add_argument("--answers", type=Path, required=True)
    parser.add_argument("--device", help="Score only this device in the selected group")
    parser.add_argument("--details", type=Path)
    parser.add_argument("--logs", type=Path, help="Write reward.txt, accuracy.json and item feedback")
    args = parser.parse_args()
    if args.group:
        result, details = grade(args.group,args.answers,(args.device,) if args.device else None)
    else:
        private = Path(__file__).resolve().parent
        question = load(private/"question.json")
        details = read_case(question, load(private/"reference.json"), args.answers)
        result = {"group": question["group"], "device": question["device"], **summarize(details)}
    if args.logs:
        args.logs.mkdir(parents=True, exist_ok=True)
        (args.logs/"reward.txt").write_text(str(result["accuracy"])+"\n", encoding="utf-8")
        (args.logs/"accuracy.json").write_text(json.dumps(result, indent=2)+"\n", encoding="utf-8")
        (args.logs/"items.json").write_text(json.dumps(details, indent=2)+"\n", encoding="utf-8")
    if args.details:
        args.details.write_text(json.dumps(details,indent=2)+"\n",encoding="utf-8")
    print(json.dumps(result))
