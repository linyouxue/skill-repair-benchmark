#!/usr/bin/env python3
"""skills/lecture-trimmer: end-to-end lecture trimming pipeline.

This orchestrator is meant to be run as **one** terminal/tool invocation to produce
both required deliverables:

- compressed_video.mp4
- compression_report.json

Pipeline
--------
1) Detect opening silence via silence-detector
2) Detect candidate pauses via pause-detector (ffmpeg, energy, or both)
3) (Optional) Filter pause candidates by scene-change overlap
4) Combine removal segments
5) Render output video with removed segments
6) Generate the final compression report JSON

This wrapper does NOT attempt to decide what is "instruction" beyond optional
visual filtering. Be conservative when removing segments.

All intermediate files are written to a work directory (default: ./_trim_work).
"""

from __future__ import annotations

import argparse
import json
import subprocess
import sys
from pathlib import Path
from typing import List


def _skills_root() -> Path:
    # /.../skills/lecture-trimmer/scripts/trim_lecture.py -> parents[2] == skills/
    return Path(__file__).resolve().parents[2]


def run(cmd: List[str]) -> None:
    print("+", " ".join(cmd))
    try:
        p = subprocess.run(cmd)
    except FileNotFoundError as e:
        # Most commonly: external binaries like ffmpeg/ffprobe are missing.
        raise SystemExit(f"Command not found: {cmd[0]} ({e})")
    if p.returncode != 0:
        raise SystemExit(p.returncode)


def _read_last_opening_end(opening_json: Path) -> float:
    try:
        data = json.loads(opening_json.read_text())
        segs = data.get("segments") or []
        if not segs:
            return 0.0
        end = float(segs[-1].get("end") or 0.0)
        return max(0.0, end)
    except Exception:
        return 0.0


def _print_segments(path: Path, title: str) -> None:
    try:
        data = json.loads(path.read_text())
        segs = data.get("segments") or []
        if not segs:
            print(title + ": (none)")
            return
        print(title + ":")
        for s in segs:
            start = float(s.get("start"))
            end = float(s.get("end"))
            dur = float(s.get("duration", end - start))
            print(f"  {start:.3f} -> {end:.3f} ({dur:.3f}s)")
    except Exception:
        return


def main() -> None:
    parser = argparse.ArgumentParser(description="Trim a lecture recording by removing non-instructional pauses")
    parser.add_argument("--input", required=True, help="Input video path")
    parser.add_argument("--output-video", default="compressed_video.mp4", help="Output video path")
    parser.add_argument("--output-report", default="compression_report.json", help="Output report path")

    parser.add_argument("--workdir", default="_trim_work", help="Directory for intermediate files")

    parser.add_argument(
        "--min-duration",
        type=float,
        default=2.0,
        help='Minimum pause length to remove in seconds (default: 2.0). Prompt says "longer than 2 seconds".',
    )
    parser.add_argument(
        "--merge-gap",
        type=float,
        default=0.05,
        help="Merge near-adjacent segments with gap <= this many seconds (default: 0.05).",
    )
    parser.add_argument(
        "--round",
        type=int,
        default=3,
        help="Round boundaries to N decimals in intermediate JSON files (default: 3).",
    )

    parser.add_argument(
        "--noise-db",
        type=float,
        default=-45.0,
        help="ffmpeg silencedetect noise threshold in dB (default: -45).",
    )

    parser.add_argument("--keep-opening", action="store_true", help="Do not remove opening even if detected")

    parser.add_argument(
        "--pause-backend",
        choices=["smart", "ffmpeg", "energy"],
        default="smart",
        help="Pause detection backend (default: smart = union of ffmpeg+energy).",
    )

    # Energy backend options (used when --pause-backend is energy or smart)
    parser.add_argument(
        "--energy-window-seconds",
        type=float,
        default=0.1,
        help="Energy window size in seconds (default: 0.1).",
    )
    parser.add_argument(
        "--energy-threshold-ratio",
        type=float,
        default=0.5,
        help="Pause-detector energy mode: low if energy < local_avg * ratio (default: 0.5).",
    )
    parser.add_argument(
        "--energy-local-window-seconds",
        type=float,
        default=30.0,
        help="Pause-detector energy mode: local averaging window (default: 30.0s).",
    )

    # Optional visual filtering
    parser.add_argument("--scene-filter", action="store_true", help="Drop pause candidates that overlap scene changes")
    parser.add_argument("--scene-threshold", type=float, default=0.25, help="Scene threshold (higher => fewer scene changes)")
    parser.add_argument("--scene-pad", type=float, default=0.35, help="Pad seconds around a scene change for overlap")

    args = parser.parse_args()

    in_path = Path(args.input)
    if not in_path.exists():
        raise FileNotFoundError(f"Input video not found: {in_path}")

    workdir = Path(args.workdir)
    workdir.mkdir(parents=True, exist_ok=True)

    skills = _skills_root()
    py = sys.executable

    # Script entry points (portable whether mounted at /skills or in-repo)
    silence_detector = skills / "silence-detector/scripts/detect_silence.py"
    pause_detector = skills / "pause-detector/scripts/detect_pauses.py"
    scene_filter = skills / "pause-detector/scripts/filter_segments_by_scene.py"
    audio_extractor = skills / "audio-extractor/scripts/extract_audio.py"
    energy_calc = skills / "energy-calculator/scripts/calc_energy.py"
    segment_combiner = skills / "segment-combiner/scripts/combine_segments.py"
    video_processor = skills / "video-processor/scripts/process_video.py"
    report_generator = skills / "report-generator/scripts/generate_report.py"

    opening_json = workdir / "opening.json"
    pauses_ffmpeg_json = workdir / "pauses_ffmpeg.json"
    pauses_energy_json = workdir / "pauses_energy.json"
    pauses_union_json = workdir / "pauses.json"
    pauses_filtered_json = workdir / "pauses_filtered.json"
    combined_json = workdir / "segments_removed.json"

    # 1) Opening detection
    run(
        [
            py,
            str(silence_detector),
            "--video",
            str(in_path),
            "--output",
            str(opening_json),
            "--noise-db",
            str(args.noise_db),
            "--min-duration",
            str(args.min_duration),
            "--round",
            str(args.round),
        ]
    )

    opening_end = _read_last_opening_end(opening_json)
    if opening_end > 0:
        print(f"Opening ends at: {opening_end:.3f}s")

    # If we are going to remove the opening, skip pause detection before the opening.
    pause_start = opening_end if (opening_end > 0 and not args.keep_opening) else 0.0

    # 2) Pause detection (one or more backends)
    pause_inputs: List[str] = []

    if args.pause_backend in ("ffmpeg", "smart"):
        run(
            [
                py,
                str(pause_detector),
                "--video",
                str(in_path),
                "--output",
                str(pauses_ffmpeg_json),
                "--noise-db",
                str(args.noise_db),
                "--min-duration",
                str(args.min_duration),
                "--start-time",
                str(pause_start),
                "--merge-gap",
                str(args.merge_gap),
                "--round",
                str(args.round),
            ]
        )
        pause_inputs.append(str(pauses_ffmpeg_json))

    if args.pause_backend in ("energy", "smart"):
        audio_wav = workdir / "audio.wav"
        energies_json = workdir / "energies.json"

        run(
            [
                py,
                str(audio_extractor),
                "--video",
                str(in_path),
                "--output",
                str(audio_wav),
                "--sample-rate",
                "16000",
            ]
        )
        run(
            [
                py,
                str(energy_calc),
                "--audio",
                str(audio_wav),
                "--output",
                str(energies_json),
                "--window-seconds",
                str(args.energy_window_seconds),
                "--start-time",
                str(pause_start),
            ]
        )
        run(
            [
                py,
                str(pause_detector),
                "--energies",
                str(energies_json),
                "--output",
                str(pauses_energy_json),
                "--threshold-ratio",
                str(args.energy_threshold_ratio),
                "--local-window-seconds",
                str(args.energy_local_window_seconds),
                "--min-duration",
                str(args.min_duration),
                "--start-time",
                str(pause_start),
                "--merge-gap",
                str(args.merge_gap),
                "--round",
                str(args.round),
            ]
        )
        pause_inputs.append(str(pauses_energy_json))

    # Union pause lists (even if only one input; combiner normalizes format)
    run(
        [
            py,
            str(segment_combiner),
            "--segments",
            *pause_inputs,
            "--output",
            str(pauses_union_json),
            "--merge-gap",
            str(args.merge_gap),
            # Do not drop on duration here; we apply duration filtering at the final combine.
            "--min-duration",
            "0",
            "--round",
            str(args.round),
        ]
    )

    # 3) Optional scene filtering
    pauses_for_combine = pauses_union_json
    if args.scene_filter:
        run(
            [
                py,
                str(scene_filter),
                "--video",
                str(in_path),
                "--segments",
                str(pauses_union_json),
                "--output",
                str(pauses_filtered_json),
                "--scene-threshold",
                str(args.scene_threshold),
                "--scene-pad",
                str(args.scene_pad),
                "--merge-gap",
                str(args.merge_gap),
                "--min-duration",
                "0",
                "--round",
                str(args.round),
            ]
        )
        pauses_for_combine = pauses_filtered_json

    # 4) Combine final removal segments (opening + pauses)
    combine_inputs: List[str] = []
    if not args.keep_opening:
        combine_inputs.append(str(opening_json))
    combine_inputs.append(str(pauses_for_combine))

    run(
        [
            py,
            str(segment_combiner),
            "--segments",
            *combine_inputs,
            "--output",
            str(combined_json),
            "--merge-gap",
            str(args.merge_gap),
            "--min-duration",
            str(args.min_duration),
            "--round",
            str(args.round),
        ]
    )

    _print_segments(combined_json, title="Segments to remove")

    # 5) Render output video
    run(
        [
            py,
            str(video_processor),
            "--input",
            str(in_path),
            "--output",
            str(args.output_video),
            "--remove-segments",
            str(combined_json),
            "--merge-gap",
            str(args.merge_gap),
        ]
    )

    # 6) Generate report
    run(
        [
            py,
            str(report_generator),
            "--original",
            str(in_path),
            "--compressed",
            str(args.output_video),
            "--segments",
            str(combined_json),
            "--output",
            str(args.output_report),
            "--round",
            str(args.round),
        ]
    )

    print("\nDone.")
    print(f"Wrote: {args.output_video}")
    print(f"Wrote: {args.output_report}")
    print(f"Workdir: {workdir}")


if __name__ == "__main__":
    main()
