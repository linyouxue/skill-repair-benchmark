---
schema_version: '1.3'
metadata:
  author_name: Ze Ma
  author_email: ze.ma@columbia.edu
  difficulty: hard
  category: media-content-production
  subcategory: video-processing
  category_confidence: high
  task_type:
  - detection
  - transformation
  modality:
  - video
  - audio
  interface:
  - terminal
  - python
  skill_type:
  - tool-workflow
  - library-api-usage
  tags:
  - video
  - audio-analysis
  - ffmpeg
  - signal-processing
verifier:
  type: test-script
  timeout_sec: 240.0
  service: main
  hardening:
    cleanup_conftests: true
agent:
  timeout_sec: 3600.0
environment:
  network_mode: public
  build_timeout_sec: 600.0
  os: linux
  cpus: 1
  memory_mb: 4096
  storage_mb: 10240
  gpus: 0
---

# Shorten a classroom recording

The recording is approximately 20 minutes long. Use the actual input duration and timestamps for all edits and reported times.

Edit the lecture in `data/input_video.mp4` and submit `compressed_video.mp4` and `compression_report.json` in the working directory. Keep the original speed and order. Do not add transitions, change the soundtrack, or replace frames.

Remove non-instructional openings if present and uninterrupted pauses longer than 2 seconds that contain no teaching activity. During a question, remove empty waiting time and keep every audible reply, including quiet students. An interval that contains writing, revealing new slide content, pointing out elements of a formula, moving the board to reveal material, or demonstrating a procedure should remain intact. Walking, camera cuts, a static slide, and an already completed formula do not by themselves count as new instruction. Review both picture and sound.

Use seconds from the beginning of this input file for all boundaries. Report each contiguous cut once, in chronological order, with no overlaps. Supply numeric fields `original_duration_seconds`, `compressed_duration_seconds`, `removed_duration_seconds`, `compression_percentage` (0–100), and an array `segments_removed`. Each entry contains numeric `start`, `end`, and `duration`. Use at least two decimal places for non-integer boundaries.

Each reference cut may match one reported cut when both endpoints are within 0.35 seconds. The score is hits divided by hits plus missed cuts plus extra cuts, pooled over the group's inputs. The report must agree with the delivered media, including the retained audio and video timeline.
