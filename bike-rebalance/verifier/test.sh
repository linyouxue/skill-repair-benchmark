#!/bin/bash
set -euo pipefail
mkdir -p /logs/verifier
python3 /verifier/score.py --input /verifier/data.json --reference /verifier/reference.json --answers /root/report.json > /logs/verifier/accuracy.json
python3 -c 'import json; print(json.load(open("/logs/verifier/accuracy.json"))["accuracy"])' > /logs/verifier/reward.txt
