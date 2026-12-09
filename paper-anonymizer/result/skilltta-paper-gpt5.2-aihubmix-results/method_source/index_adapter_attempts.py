"""Check adapter request and response hashes and summarize preserved calls."""
import gzip
import hashlib
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
ROUTE = "gpt-5.2@AIHUBMIX-default"


def sha256(data):
    return hashlib.sha256(data).hexdigest()


def main():
    records = []
    for receipt in sorted((ROOT / "training").glob(
        "skilltta-adapter-*/method_evidence/model_calls/*/attempt-*/receipt.json"
    )):
        metadata = json.loads(receipt.read_text())
        call = receipt.parent.parent
        archive = call / "request.json.gz"
        payload = gzip.decompress(archive.read_bytes()) if archive.is_file() else (call / "request.json").read_bytes()
        request = json.loads(payload)
        assert request["model"] == metadata["model"] == ROUTE, receipt
        assert request["reasoning_effort"] == metadata["reasoning_effort"] == "xhigh", receipt
        assert sha256(payload) == metadata["request_sha256"], receipt
        response = receipt.with_name("response.raw.json")
        if not response.exists():
            response = receipt.with_name("response.sse" if request.get("stream") else "response.json")
        if metadata["response_sha256"] is not None:
            assert sha256(response.read_bytes()) == metadata["response_sha256"], receipt
        records.append({
            "adapter_attempt": receipt.relative_to(ROOT).parts[1],
            "call_id": metadata["call_id"],
            "receipt": str(receipt.relative_to(ROOT)),
            "request_sha256": metadata["request_sha256"],
            "response_sha256": metadata["response_sha256"],
            "http_status": metadata["http_status"],
            "finish_reason": metadata["finish_reason"],
            "elapsed_sec": metadata["elapsed_sec"],
            "stream": bool(request.get("stream")),
        })
    output = ROOT / "audit/adapter-attempt-index.json"
    output.write_text(json.dumps({"model": ROUTE, "records": records}, indent=2) + "\n")
    print(f"Verified {len(records)} adapter receipts")


if __name__ == "__main__":
    main()
