"""Replay pinned public documents through the exported verifier and check item-level grading."""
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
from unittest.mock import Mock

import build

ROOT = build.ROOT
EVAL = build.EVAL
sys.path[:0] = [str(EVAL), str(EVAL / "verifier")]
import prepare_task
import score
import read_submission as submission


def shell_grade(task, answers, shell):
    logs = task / "logs"
    env = {**os.environ, "ANSWERS_DIR": str(answers.resolve()), "VERIFIER_LOGS": str(logs.resolve())}
    subprocess.run([shell, "verifier/test.sh"], cwd=task, env=env, check=True, stdout=subprocess.DEVNULL)
    result = score.load(logs / "accuracy.json")
    details = score.load(logs / "items.json")
    assert float((logs / "reward.txt").read_text()) == result["accuracy"]
    assert result["total"] == len(details) and result["correct"] == sum(r["hit"] for r in details)
    return result


def source_files(directory, dev, pin):
    stem = pin["stems"].get(dev, "dev_" + dev)
    paths = [directory / (stem + suffix) for suffix in (".txt", ".txt.const")]
    for p in paths:
        data = p.read_bytes()
        digest = hashlib.sha1(f"blob {len(data)}\0".encode() + data).hexdigest()
        if digest != pin["git_blobs"][p.name]:
            raise ValueError(f"{p.name} differs from the pinned upstream file")
    return paths


def grade_text(q, ref, desc, nums):
    # Let the same file parser read in-memory text without altering the upstream files.
    def file(text):
        return Mock(read_text=lambda **kwargs: text)

    return score.grade_case(ref, q, submission.declarations(file(desc)),
                            submission.constants(file(nums), q["architectures"]))


def one_miss(items, name, field, arch=None):
    lost = [row for row in items if not row["hit"]]
    assert len(lost) == 1 and (lost[0]["name"], lost[0]["field"]) == (name, field), lost
    if arch:
        bad = [a for a, n in lost[0]["actual"].items() if n != lost[0]["expected"]]
        assert bad == [arch], lost


def check_bool_alias():
    """Guards the original-file parser from the benchmark added in PR #95 (3ff5677d0)."""
    name = "EXAMPLE_SWITCH"
    ref = {name: {"direction": "in", "type": "bool", "numbers": {"amd64": 42, "386": 42}}}
    q = {"interfaces": [name], "architectures": build.ARCHES}
    nums = "arches = amd64, 386\nEXAMPLE_SWITCH = 42\n"

    def result(arg, aliases=""):
        declaration = f"ioctl$example(dummy fd, command const[{name}], setting {arg})\n"
        return grade_text(q, ref, aliases + declaration, nums)

    for arg in ("ptr[in,boolptr]", "ptr[in,intptr[0:1]]", "ptr[in,intptr[0x0:0x01]]"):
        assert all(row["hit"] for row in result(arg)), arg
    aliases = "type First intptr[0:1]\ntype Second First\n"
    assert all(row["hit"] for row in result("ptr[in, Second]", aliases))
    for arg in ("ptr[in,intptr[0:2]]", "ptr[in,int32[0:1]]", "ptr[out,boolptr]", "intptr[0:1]"):
        one_miss(result(arg), name, "declaration")
    basic = f"ioctl$example(dummy fd, command const[{name}], setting ptr[in,boolptr])\n"
    for answers in ("", basic + basic):
        one_miss(grade_text(q, ref, answers, nums), name, "declaration")
    for table in ("arches = amd64, 386\n", nums + "EXAMPLE_SWITCH = 42\n"):
        one_miss(grade_text(q, ref, basic, table), name, "number")
    return {"equivalent_full_credit": 4, "different_lost_declaration_only": 4,
            "missing_or_duplicate_lost_one_item": 4}


def check_static_answer_forms():
    question = {"interfaces": ["EXAMPLE"], "architectures": ["amd64", "386"]}
    gt = {"EXAMPLE": {"direction": "none", "type": "none",
                      "numbers": {"amd64": 17, "386": 23}}}

    def hits(table, expr=None):
        values = submission.constants(Mock(read_text=lambda **_: table), question["architectures"])
        direction, kind = submission.signature(expr, {})
        row = {"name": "EXAMPLE", "direction": direction, "type": kind}
        items = score.grade_case(gt, question, {"interfaces": [row]}, values)
        return [item["hit"] for item in items]

    header = "arches = amd64, 386\n"
    normal = header + "EXAMPLE = 17, 386:23\n"
    for table in (normal, header + "EXAMPLE[amd64] = 17\ni386 EXAMPLE = 23\n",
                  "arches = amd64\nEXAMPLE = 17\narches = 386\nEXAMPLE = 23\n",
                  "amd64 EXAMPLE = 17\nEXAMPLE[i386] = 23\n"):
        assert hits(table) == [True, True, True]
    assert hits(normal + "i386 EXAMPLE = 99\n") == [True, True, False]
    assert hits(header + "EXAMPLE[amd64] = 17\n") == [True, True, False]
    assert hits(header + "EXAMPLE = 17, 23\n") == [True, False, False]
    for zero in ("const[0]", "const[0x00]", "intptr[0]", "int32[0:0x0]"):
        assert hits(normal, zero) == [True, True, True]
    for other in ("const[1]", "intptr[0:1]", "ptr[in,int32[0:0]]", "0"):
        assert hits(normal, other) == [False, True, True]
    gt["EXAMPLE"].update(direction="value", type="word")
    assert hits(normal, "const[0]") == [False, True, True]
    assert hits(normal, "intptr[0]") == [False, True, True]
    gt["EXAMPLE"]["numbers"]["386"] = 17
    assert hits(header + "EXAMPLE[amd64] = 17\n", "intptr") == [True, False]
    assert hits(header + "EXAMPLE = 17\n", "intptr") == [True, True]


def check_faults(q, ref, descpath, constpath):
    decls = submission.declarations(descpath)["interfaces"]
    values = submission.constants(constpath, q["architectures"])
    params = {r["name"]: r for r in decls if r["name"] in ref}
    nums = {(r["name"], r["arch"]): r for r in values if r["name"] in ref}

    def grade():
        return score.grade_case(ref, q, {"interfaces": decls}, values)

    for name in ref:
        for arch in q["architectures"]:
            row = nums[name, arch]
            original = row["value"]
            row["value"] = int(original, 0) ^ 1
            one_miss(grade(), name, "number", arch)
            row["value"] = original
        row = params[name]
        for field, alternatives in (("direction", ("in", "out")), ("type", ("int8", "int64"))):
            original = row[field]
            row[field] = next(v for v in alternatives if v != original)
            one_miss(grade(), name, "declaration")
            row[field] = original
    assert all(item["hit"] for item in grade())


def check_documented_forms(q, ref, desc, nums):
    """Regressions for the three declaration misgrades in PR #104."""
    mask = [
        ("mask32", "ptr[out,flags[audit_bits,int32]]", "", True),
        ("qualified_set_name", "ptr[out,flags[audit$bits,int32]]", "", True),
        ("base_alias", "ptr[out,flags[audit_bits,audit_u32]]", "", True),
        ("mask64", "ptr[out,flags[audit_bits,int64]]", "", False),
        ("unsized_mask", "ptr[out,flags[audit_bits]]", "", False),
        ("wrong_direction", "ptr[in,flags[audit_bits,int32]]", "", False),
    ]
    samples = {
        "CDROM_CLEAR_OPTIONS": [
            ("qualified_set_name", "flags[audit$bits]", "", True),
            ("wrong_kind", "int64", "", False),
        ],
        "RTC_VL_READ": mask,
        "USBDEVFS_GET_CAPABILITIES": mask,
        "VIDIOC_OVERLAY": [
            ("bool32", "ptr[in,bool32]", "", True),
            ("expanded", "ptr[in,int32[0:1]]", "", True),
            ("local_alias", "ptr[in,audit_switch]", "", True),
            ("bool64", "ptr[in,bool64]", "", False),
            ("wrong_direction", "ptr[out,bool32]", "", False),
        ],
        "RTC_RD_TIME": [
            ("timeout", "ptr[out,rtc_time]", " (timeout[100])", True),
            ("attributes", "ptr[out,rtc_time]", " (timeout[100], prog_timeout[200])", True),
            ("wrong_direction", "ptr[in,rtc_time]", " (timeout[100])", False),
            ("unclosed_attribute", "ptr[out,rtc_time]", " (timeout[100]", False),
        ],
        "FIONREAD": [
            ("count", "ptr[out,int32]", "", True),
            ("mask_instead_of_count", "ptr[out,flags[audit_bits,int32]]", "", False),
        ],
    }
    # Only the static parser consumes these inert fragments. The other rows and
    # all architecture values come from the pinned, unmodified reference texts.
    base = "audit_bits = 1, 2\naudit$bits = 1, 2\ntype audit_u32 int32\ntype audit_switch bool32\n" + desc
    combined = base
    checks = {}
    for name in q["interfaces"]:
        if name not in samples:
            continue
        command = re.compile(rf"^ioctl\$[^\n]*\bconst\[{name}\][^\n]*$", re.M)
        scores = {}
        for label, arg, suffix, correct in samples[name]:
            line = f"ioctl$audit_{name}(unused audit_placeholder, cmd const[{name}], arg {arg}){suffix}"
            text, count = command.subn(line, base)
            assert count == 1, name
            rows = grade_text(q, ref, text, nums)
            if correct:
                assert all(row["hit"] for row in rows), (name, label)
                if not scores:
                    combined = command.sub(line, combined)
            else:
                one_miss(rows, name, "declaration")
            scores[label] = score.summarize(rows)["correct"]
        checks[name] = scores
    rows = grade_text(q, ref, combined, nums)
    assert all(row["hit"] for row in rows)
    return score.summarize(rows)["correct"], checks


def wrong_386(constpath, name, numbers):
    original = constpath.read_bytes()
    text = original.decode("utf-8")
    pattern = r"^" + re.escape(name) + r"[ \t]*=(.*)$"
    match = re.search(pattern, text, re.M)
    terms = []
    for term in match[1].split(","):
        *arches, value = term.strip().split(":")
        if "386" in arches:
            arches.remove("386")
            if not arches:
                continue
        terms.append(":".join([*arches, value]))
    terms.append(f"386:{numbers['386'] ^ 1}")
    line = name + " = " + ", ".join(terms)
    wrong, count = re.subn(pattern, line, text, flags=re.M)
    assert count == 1
    # The pinned files contain extra architectures. Keep those values intact too.
    header = re.search(r"^arches\s*=([^\n]+)", text, re.M)
    all_arches = [a.strip() for a in header[1].split(",")]
    def values():
        return {r["arch"]: score.uint32(r["value"]) for r in submission.constants(constpath, all_arches)
                if r["name"] == name}
    before = values()
    constpath.write_bytes(wrong.encode("utf-8"))
    assert values() == {**before, "386": numbers["386"] ^ 1}
    return original


def check_device(task, folder, shell, upstream, pin):
    q = score.load(task / "verifier/question.json")
    ref = score.load(task / "verifier/reference.json")
    assert list(ref) == q["interfaces"] and q == score.load(task / "environment/data/question.json")
    assert not list((task / "environment").rglob("reference.json"))
    assert not list((task / "environment").rglob("interfaces.tsv"))
    dev = q["device"]
    filename = "dev_" + dev + ".txt"
    prompt = (task / "task.md").read_text(encoding="utf-8")
    for suffix in ("", ".const"):
        assert f"`/opt/syzkaller/sys/linux/{filename}{suffix}`" in prompt
    assert ".tsv" not in prompt
    folder.mkdir(parents=True)
    empty = shell_grade(task, folder, shell)
    total = empty["total"]
    assert not empty["correct"]
    paths = [folder / filename, folder / (filename + ".const")]
    for origin, path in zip(source_files(upstream, dev, pin), paths):
        shutil.copyfile(origin, path)
    assert shell_grade(task, folder, shell)["correct"] == total
    desc, nums = (p.read_text(encoding="utf-8") for p in paths)

    def formatted(text):
        return "# layout only\r\n" + "\r\n".join(line + "  " for line in text.splitlines()) + "\r\n"

    for a, b in ((formatted(desc), nums), (desc, formatted(nums)), (formatted(desc), formatted(nums))):
        assert all(row["hit"] for row in grade_text(q, ref, a, b))
    result = {"total": total, "standard_correct": total, "empty_correct": 0, "format_checks": 3,
              "single_number_faults": 2 * len(ref), "single_direction_faults": len(ref),
              "single_type_faults": len(ref)}
    alternate, checks = check_documented_forms(q, ref, desc, nums)
    result["alternate_forms_correct"] = alternate
    if checks:
        result["declaration_checks"] = checks
    if dev == "cdrom":
        expanded = re.sub(r"\bboolptr\b", "intptr[0:1]", desc)
        assert expanded != desc
        result["expanded_bool_correct"] = score.summarize(grade_text(q, ref, expanded, nums))["correct"]
        assert result["expanded_bool_correct"] == total
    if "FDGETDRVTYP" in ref:
        # Regression for the fixed byte-array length in the dataset from PR #95 (3ff5677d0).
        size_results = {}
        for length, expected in (("0x10", total), ("16:0x10", total),
                                 ("0x11", total - 1), ("16:17", total - 1)):
            variant, count = re.subn(r"(array\[int8,\s*)16\]", rf"\g<1>{length}]", desc)
            assert count
            rows = grade_text(q, ref, variant, nums)
            if expected != total:
                one_miss(rows, "FDGETDRVTYP", "declaration")
            size_results[length] = score.summarize(rows)["correct"]
            assert size_results[length] == expected
        result["byte_array_length_correct"] = size_results
    check_faults(q, ref, *paths)
    return result


def run(opts):
    shell = opts.shell or shutil.which("sh")
    if not shell:
        raise ValueError("Specify a POSIX shell with --shell")
    check_static_answer_forms()
    for path, data in build.groups():
        assert score.load(path) == data, path
    for path, source in score.load(ROOT / "source/provenance.json").items():
        b = (EVAL / "shared/environment" / path).read_bytes()
        assert hashlib.sha256(b).hexdigest() == source["sha256"], path
    pin = score.load(ROOT / "source/replay.json")
    report = {"repair": {}, "upstream_commit": pin["commit"], "boolean_alias": check_bool_alias(), "groups": {}}
    with tempfile.TemporaryDirectory() as directory:
        tmp = Path(directory)
        diagnostic = prepare_task.prepare("train", tmp / "train")
        selected = score.load(EVAL / "splits.json")["diagnosis"]
        components = score.load(diagnostic / "index.json")["devices"]
        assert [(c["device"], c["rollout_id"]) for c in components] == [
            (c["device"], c["rollout_id"]) for c in selected]
        for component in components:
            index = diagnostic / component["index"]
            case = index.parent
            assert score.load(index)["rollout_id"] == component["rollout_id"]
            assert score.load(case / "inputs/question.json")["device"] == component["device"]
            records = score.load(case / "records/index.json")
            assert (case / records["source_run"]).is_file()
            assert (case / records["transcript"]).is_file()
            for entry in records["records"].values():
                assert (case / entry["archive_path"]).is_file()
        excluded = {"verifier", "accuracy.json", "reward.txt", "items.json", "allowed_feedback.json",
                    "expected_output.json", "reference.json"}
        assert not any(path.name in excluded for path in diagnostic.rglob("*"))
        for group in score.GROUPS:
            packet = prepare_task.prepare(group, tmp / f"{group}-questions")
            components = score.load(packet / "index.json")["devices"]
            assert len(components) == 3
            assert all(score.load(packet / c["question"]) == score.load(
                EVAL / group / "inputs" / (c["device"] + ".json")) for c in components)
        repair = tmp / "upstream"
        prepare_task.import_repair(opts.skillsbench, repair)
        repair_pin = score.load(ROOT / "source/repair.json")
        files = {f.relative_to(repair).as_posix() for f in repair.rglob("*") if f.is_file()}
        assert files == set(repair_pin["files"])
        report["repair"] = {"commit": repair_pin["commit"], "matching_upstream_files": len(files)}
        for group, denominator in zip(score.GROUPS, (105, 129, 105, 129)):
            folder = tmp / group / "answers"
            expected = build.PANELS[int(group[-1]) // 2]
            assert set(score.group_devices(group)) == set(expected)
            cases = {}
            for dev in expected:
                task = prepare_task.prepare(group, tmp / group / "tasks" / dev, dev)
                cases[dev] = check_device(task, folder / dev, shell, opts.upstream_texts, pin)
            result, items = score.grade(group, folder)
            assert result["correct"] == result["total"] == denominator
            first = expected[0]
            q = score.load(EVAL / group / "inputs" / (first + ".json"))
            ref = score.load(EVAL / group / "verifier/expected_output.json")[first]
            name = q["interfaces"][0]
            file = folder / first / ("dev_" + first + ".txt.const")
            original = wrong_386(file, name, ref[name]["numbers"])
            changed, details = score.grade(group, folder)
            one_miss(details, name, "number", "386")
            assert changed["total"] == denominator and changed["correct"] == denominator - 1
            assert shell_grade(tmp / group / "tasks" / first, folder / first, shell)["correct"] == cases[first]["total"] - 1
            file.write_bytes(original)
            archived = tmp / group / "withheld"
            (folder / first).rename(archived)
            incomplete, _ = score.grade(group, folder)
            assert incomplete["total"] == denominator and incomplete["correct"] == denominator - cases[first]["total"]
            report["groups"][group] = {"total": denominator, "standard_correct": result["correct"],
                "alternate_forms_correct": sum(case["alternate_forms_correct"] for case in cases.values()),
                "one_bad_value_correct": changed["correct"], "withheld_device_correct": incomplete["correct"], "cases": cases}
    return report


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--skillsbench", type=Path, required=True)
    parser.add_argument("--upstream-texts", type=Path, required=True, help="Pinned upstream sys/linux text directory")
    parser.add_argument("--shell")
    parser.add_argument("--output", type=Path)
    opts = parser.parse_args()
    result = json.dumps(run(opts), indent=2) + "\n"
    if opts.output:
        opts.output.write_text(result, encoding="utf-8", newline="\n")
    else:
        print(result)
