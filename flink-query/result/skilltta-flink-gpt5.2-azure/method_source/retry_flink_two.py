import fcntl
import json
from pathlib import Path
from run_flink_matrix import run_attempt, atomic_json, EVIDENCE

pairs = (("repair", "repair-01", "r011", "r012", "Gateway timeout on both earlier attempts; read timeout protection now active"),
         ("stages", "stages-03", "r031", "r032", "Iteration budget exhausted with empty Flink output on the previous attempt"))
with (EVIDENCE / "matrix.lock").open("a") as lock:
    fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
    matrix_path = EVIDENCE / "matrix.json"
    matrix = json.loads(matrix_path.read_text())
    journal = EVIDENCE / "targeted-retry-20261130.json"
    records = {}
    for split, slot, old, new, reason in pairs:
        prefix = f"skilltta-flink-{split}-"
        assert matrix[slot]["attempt"] == prefix + old
        records[slot] = {"old_attempt": prefix + old, "new_attempt": prefix + new,
                         "reason": reason, "status": "queued",
                         "configuration": "Existing Azure launcher; 900-second gateway read cap"}
    atomic_json(journal, records)
    for split, slot, old, new, reason in pairs:
        record = records[slot]
        record["status"] = "running"
        atomic_json(journal, records)
        row = run_attempt(split, record["new_attempt"])
        previous = matrix[slot]
        row["prior_attempts"] = [*previous.get("prior_attempts", []), previous["attempt"]]
        matrix[slot] = row
        atomic_json(matrix_path, matrix)
        record.update(status="finished", review=row["status"], reward=row["reward"])
        atomic_json(journal, records)
