#!/bin/bash
set -euo pipefail
mkdir -p /logs/verifier
python3 /verifier/score_accuracy.py --labels /verifier/labels.csv --predictions /root/results.csv \
    --sample-rate-hz "$(cat /verifier/sample_rate_hz.txt)" > /logs/verifier/accuracy.json
python3 -c 'import json; print(json.load(open("/logs/verifier/accuracy.json"))["accuracy"])' > /logs/verifier/reward.txt
