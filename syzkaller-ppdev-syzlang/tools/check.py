"""Calibrate the exported static graders against published text and isolated mistakes."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
from urllib.request import urlopen

ROOT = Path(__file__).resolve().parents[1]
EVAL = ROOT / "evaluation"
sys.path[:0] = [str(EVAL), str(EVAL / "verifier")]
import prepare_task
import read_submission
import score


def verified_texts(cache):
    sources = score.load(ROOT / "source/provenance.json")
    texts = {}
    for source, meta in sources.items():
        if source.startswith("sys/linux/"):
            name = Path(source).name
            if cache is None:
                with urlopen(meta["url"], timeout=30) as response:
                    data = response.read()
            else:
                data = (cache / name).read_bytes()
            if hashlib.sha256(data).hexdigest() != meta["sha256"]:
                raise ValueError(f"Reference source changed: {name}")
            texts[name] = data.decode()
    return texts


def constant_row(name, values, formatted=False):
    arch_names = {"amd64": "x86_64", "386": "i386"} if formatted else {}
    pairs = list(values.items())
    if formatted:
        pairs.reverse()
    return name + " = " + ", ".join(
        f"{arch_names.get(a,a)}:{hex(v) if formatted else v}" for a,v in pairs)


def declaration_variants(line, index):
    """Change the spelling of an existing field, or change just its passing convention."""
    func, body = line.split("(", 1)
    fields = read_submission.split_args(body.partition("#")[0].strip()[:-1])
    if len(fields) == 2:
        return line, func + "(" + ", ".join(fields + ["arg intptr"]) + ")"
    label, expr = fields[2].split(None, 1)
    alias = f"doc_alias_{index}"
    equivalent = (f"type {alias}_base {expr}\ntype {alias} {alias}_base\n" +
                  func + "(" + ", ".join(fields[:2] + [f"{label} {alias}"]) + ")")
    pointer = re.fullmatch(r"ptr\[(inout|in|out),\s*(.+)\]", expr)
    if pointer:
        changed = "in" if pointer[1] != "in" else "out"
        wrong_expr = f"ptr[{changed}, {pointer[2]}]"
    else:
        wrong_expr = f"ptr[in, {expr}]"
    wrong = func + "(" + ", ".join(fields[:2] + [label+" "+wrong_expr]) + ")"
    return equivalent, wrong


def shell_grade(task, answers, shell):
    logs = task / "logs"
    env = {**os.environ, "ANSWERS_DIR": str(answers.resolve()), "VERIFIER_LOGS": str(logs.resolve())}
    subprocess.run([shell, "verifier/test.sh"], cwd=task, env=env,
                   check=True, stdout=subprocess.DEVNULL)
    result = score.load(logs / "accuracy.json")
    assert float((logs / "reward.txt").read_text()) == result["accuracy"]
    assert sum(i["hit"] for i in score.load(logs / "items.json")) == result["correct"]
    return result


def check_device(task, answers, texts, shell):
    private = task / "verifier"
    q = score.load(private / "question.json")
    ref = score.load(private / "reference.json")
    names, arches = q["interfaces"], q["architectures"]
    assert list(ref) == names and score.load(task / "environment/data/question.json") == q
    assert {p.name for p in (task/"environment/data").iterdir()} == {"question.json","include","device-guide.txt"}
    assert set(p.name for p in (task/"environment").iterdir()) == {"data","Dockerfile"}
    source = EVAL/"shared/environment"
    guide, = (source/"guides").glob(q["device"] + ".*")
    assert (task/"environment/data/device-guide.txt").read_bytes() == guide.read_bytes()
    for h in (source/"include").rglob("*.h"):
        assert (task/"environment/data"/h.relative_to(source)).read_bytes() == h.read_bytes()
    for name in ("score.py", "read_submission.py", "test.sh"):
        assert (private/name).read_bytes() == (EVAL/"verifier"/name).read_bytes()
    dev = q["device"]
    decl = answers / ("dev_" + dev + ".txt")
    nums = answers / (decl.name + ".const")
    answers.mkdir(parents=True)
    empty = shell_grade(task, answers, shell)
    assert empty["correct"] == 0
    decl.write_text(texts[decl.name], encoding="utf-8")
    nums.write_text(texts[nums.name], encoding="utf-8")
    native = shell_grade(task, answers, shell)
    total = native["total"]
    assert native["correct"] == total == empty["total"]
    upstream_lines = texts[decl.name].splitlines()
    lines = [upstream_lines[ref[n]["description_line"] - 1] for n in names]
    alts, wrongs = zip(*(declaration_variants(line, i) for i,line in enumerate(lines)))
    pairs = [{a: ref[n]["numbers"][a] for a in arches} for n in names]
    basic_header = "arches = " + ", ".join(arches)
    fmt_header = "arches = " + ", ".join({"amd64":"x86_64","386":"i386"}[a] for a in reversed(arches))
    original = [constant_row(n, pair) for n,pair in zip(names, pairs)]
    formatted = [constant_row(n, pair, True) for n,pair in zip(names, pairs)]

    def write(path, records):
        path.write_text("\n".join(records)+"\n", encoding="utf-8")

    equivalent = {}
    for style, declarations, header, values in (
        ("format", list(reversed(lines)), fmt_header, reversed(formatted)),
        ("aliases", alts, basic_header, original),
        ("combined", list(reversed(alts)), fmt_header, reversed(formatted)),
    ):
        write(decl, declarations)
        write(nums, [header, *values])
        result = shell_grade(task, answers, shell)
        equivalent[style] = result["correct"]
        assert result["correct"] == total, (dev,style,result)

    def only_miss(name, field, arch=None):
        items = score.read_case(q, ref, answers)
        missed = [i for i in items if not i["hit"]]
        assert len(items) == total and len(missed) == 1, (dev,name,field,missed)
        item = missed[0]
        assert (item["name"], item["field"]) == (name, field), item
        if arch:
            assert [a for a,v in item["actual"].items() if v != item["expected"]] == [arch], item

    write(decl, lines)
    mutations = 0
    for index, (name, pair) in enumerate(zip(names, pairs)):
        for arch, good in pair.items():
            bad = next((v for v in pair.values() if v != good), good ^ 1)
            changed = original.copy()
            changed[index] = constant_row(name, {**pair, arch: bad})
            write(nums, [basic_header, *changed])
            only_miss(name, "number", arch)
            mutations += 1
    write(nums, [basic_header, *original])
    for i, wrong in enumerate(wrongs):
        changed = lines.copy()
        changed[i] = wrong
        write(decl, changed)
        only_miss(names[i], "declaration")
    for changed in (lines[1:], [*lines, lines[0]]):
        write(decl, changed)
        only_miss(names[0], "declaration")
    write(decl, lines)
    # Removing the whole row drops one item for a shared value and two for differing values.
    for changed in (original[1:], [*original, original[0]]):
        write(nums, [basic_header,*changed])
        missed = [i for i in score.read_case(q, ref, answers) if not i["hit"]]
        assert len(missed) == len(set(pairs[0].values()))
        assert all(i["name"] == names[0] and i["field"] == "number" for i in missed)
    write(nums, [basic_header,*original])
    example = None
    if dev in ("rtc", "video4linux"):
        name = next(n for n, pair in zip(names, pairs) if len(set(pair.values())) == 2)
        index = names.index(name)
        arch = arches[-1]
        pair = pairs[index]
        bad = next((v for v in pair.values() if v != pair[arch]), pair[arch] ^ 1)
        changed = original.copy()
        changed[index] = constant_row(name, {**pair,arch:bad})
        write(nums, [basic_header,*changed])
        item_result = shell_grade(task, answers, shell)
        assert item_result["correct"] == total-1
        example = {"interface":name,"arch":arch,"expected":pair[arch],"submitted":bad}
    return {"total":total,"upstream_correct":native["correct"],"equivalent_correct":equivalent,
            "empty_correct":0,"single_number_faults":mutations,"single_declaration_faults":len(names),
            "missing_duplicate_checks":4,"single_error_example":example}


def main(opts):
    texts = verified_texts(opts.upstream_texts)
    shell = opts.shell or shutil.which("sh") or shutil.which("bash")
    if not shell:
        raise ValueError("Pass --shell with a POSIX sh or Bash executable")
    report = {"repair": {}, "groups": {}}
    with tempfile.TemporaryDirectory() as tmp:
        work = Path(tmp)
        repair = prepare_task.prepare("repair",work/"repair",checkout=opts.skillsbench)
        pin = score.load(ROOT/"source/repair.json")
        paths = {p.relative_to(repair).as_posix() for p in repair.rglob("*") if p.is_file()}
        assert paths == set(pin["files"])
        report["repair"] = {"commit":pin["commit"], "matching_upstream_files":len(paths)}
        refs = score.load(EVAL/"verifier/reference.json")
        panels = (("rtc","uinput","cdrom"), ("video4linux","block","ptmx"))
        assert set(panels[0]).isdisjoint(panels[1])
        for index, devices in enumerate(panels):
            small, large = score.GROUPS[2*index:2*index+2]
            assert set(score.group_devices(small)) == set(score.group_devices(large)) == set(devices)
            for dev, quota in zip(devices,(6,3,0)):
                a,b = [score.load(EVAL/g/"inputs"/(dev+".json")) for g in (small,large)]
                assert a["architectures"] == b["architectures"] == ["amd64","386"]
                assert a["interfaces"] == b["interfaces"][:16] and len(a["interfaces"]) == 16
                assert len(b["interfaces"]) == len(set(b["interfaces"])) == len(refs[dev]) == 20
                for q in (a,b):
                    assert sum(len(set(refs[dev][n]["numbers"].values()))==2 for n in q["interfaces"]) == quota
        for group, total in zip(score.GROUPS,(105,129,105,129)):
            cases = {}
            snapshots = work/group/"answers"
            for dev in score.group_devices(group):
                task = prepare_task.prepare(group,work/group/"tasks"/dev,dev)
                cases[dev] = check_device(task,snapshots/dev,texts,shell)
            aggregate, items = score.grade(group,snapshots)
            failures = [item for item in items if not item["hit"]]
            example, = (c["single_error_example"] for c in cases.values() if c["single_error_example"])
            assert aggregate["total"] == total and aggregate["correct"] == total-1
            assert len(failures)==1 and failures[0]["name"] == example["interface"]
            report["groups"][group] = {
                "total":total,"upstream_correct":sum(c["upstream_correct"] for c in cases.values()),
                "single_number_faults":sum(c["single_number_faults"] for c in cases.values()),
                "single_declaration_faults":sum(c["single_declaration_faults"] for c in cases.values()),
                "one_bad_value_correct":aggregate["correct"],"cases":cases}
    print(json.dumps(report, indent=2))
    if opts.output:
        opts.output.write_text(json.dumps(report,indent=2)+"\n",encoding="utf-8")


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--skillsbench", type=Path, required=True)
    p.add_argument("--upstream-texts", type=Path, help="Optional local directory with the twelve pinned public source files")
    p.add_argument("--shell", help="sh / Bash executable for testing the actual verifier/test.sh")
    p.add_argument("--output", type=Path)
    main(p.parse_args())
