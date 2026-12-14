#!/bin/sh
set -eu
mkdir -p /logs/verifier
python3 /verifier/score_accuracy.py
for f in compressed_video.mp4 compression_report.json; do
  if [ -f "/root/$f" ]; then cp "/root/$f" "/logs/verifier/$f"; fi
done
