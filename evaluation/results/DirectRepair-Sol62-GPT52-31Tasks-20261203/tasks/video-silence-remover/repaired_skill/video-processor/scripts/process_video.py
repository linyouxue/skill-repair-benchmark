#!/usr/bin/env python3
"""Detect (or load) cuts and produce the edited MP4 and its cut report."""

import argparse
import json
import math
import os
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory


SKILLS_ROOT = Path(__file__).resolve().parents[2]


def run_skill(skill, script, *args):
    path = SKILLS_ROOT / skill / "scripts" / script
    if not path.is_file():
        raise ValueError(f"Missing {path}; keep the task skills together under one directory")
    subprocess.run([sys.executable, str(path), *map(str, args)], check=True)


def get_video_duration(path):
    output = subprocess.check_output([
        "ffprobe", "-v", "error", "-show_entries", "format=duration",
        "-of", "default=noprint_wrappers=1:nokey=1", str(path),
    ], text=True)
    duration = float(output.strip())
    if not math.isfinite(duration) or duration <= 0:
        raise ValueError(f"Invalid media duration for {path}: {duration}")
    return duration


def load_segments(segment_files):
    segments = []
    for path in segment_files:
        data = json.loads(Path(path).read_text())
        if isinstance(data, dict):
            data = data["segments"] if "segments" in data else [data]
        if not isinstance(data, list):
            raise ValueError(f"Expected a list of cut intervals in {path}")
        segments.extend(data)
    return segments


def detect_segments(input_path, work, opening_override):
    audio = work / "audio.wav"
    energies = work / "energies.json"
    opening = work / "opening.json"
    pauses = work / "pauses.json"
    run_skill("audio-extractor", "extract_audio.py", "--video", input_path, "--output", audio)
    run_skill("energy-calculator", "calc_energy.py", "--audio", audio, "--output", energies)
    if opening_override is None:
        run_skill("silence-detector", "detect_silence.py", "--energies", energies, "--output", opening)
        intro = load_segments([opening])
        opening_end = intro[0]["end"] if intro else 0
    else:
        opening_end = opening_override
        intro = [{"start": 0, "end": opening_end}] if opening_end > 0 else []
    # Pause detection uses one-second bins; don't start on a partial intro bin.
    run_skill("pause-detector", "detect_pauses.py", "--energies", energies,
              "--start-time", math.ceil(opening_end), "--output", pauses)
    return intro + load_segments([pauses])


def normalize_segments(segments, total_duration):
    bounded = []
    for segment in segments:
        start, end = float(segment["start"]), float(segment["end"])
        if not (math.isfinite(start) and math.isfinite(end) and start < end):
            raise ValueError(f"Invalid cut interval: {segment}")
        # The last audio energy bin may extend past the source duration.
        start, end = round(max(0, start), 6), round(min(total_duration, end), 6)
        if start < end:
            bounded.append((start, end))
    merged = []
    for start, end in sorted(bounded):
        if merged and start <= merged[-1][1]:
            merged[-1][1] = max(merged[-1][1], end)
        else:
            merged.append([start, end])
    return [{"start": start, "end": end, "duration": round(end - start, 6)}
            for start, end in merged]


def calculate_keep_segments(remove_segments, total_duration):
    keep = []
    cursor = 0.0
    for cut in remove_segments:
        if cursor < cut["start"]:
            keep.append((cursor, cut["start"]))
        cursor = cut["end"]
    if cursor < total_duration:
        keep.append((cursor, total_duration))
    return keep


def build_ffmpeg_filter(remove_segments, keep_segments):
    parts = []
    if remove_segments:
        exclude = "+".join(f"gte(t,{s['start']:.6f})*lt(t,{s['end']:.6f})" for s in remove_segments)
        shift = "+".join(f"{s['duration']:.6f}*gte(T,{s['end']:.6f})" for s in remove_segments)
        # Shift video by the actual cut lengths, not by rounded per-clip frame counts.
        parts.append(f"[0:v:0]select='not({exclude})',setpts='PTS-round(({shift})/TB)'[outv]")
    else:
        parts.append("[0:v:0]null[outv]")
    for i, (start, end) in enumerate(keep_segments):
        parts.append(f"[0:a:0]atrim=start={start:.6f}:end={end:.6f},asetpts=PTS-STARTPTS[a{i}]")
    inputs = "".join(f"[a{i}]" for i in range(len(keep_segments)))
    parts.append(f"{inputs}concat=n={len(keep_segments)}:v=0:a=1[outa]")
    return ";".join(parts)


def process_video(input_path, output_path, remove_segments, keep_segments, work):
    # A file avoids shell quoting and command-line length limits for many pauses.
    graph = work / "edits.ffgraph"
    graph.write_text(build_ffmpeg_filter(remove_segments, keep_segments))
    subprocess.run([
        "ffmpeg", "-hide_banner", "-nostdin", "-v", "error", "-xerror", "-y", "-threads", "4",
        "-i", str(input_path), "-filter_complex_threads", "2", "-filter_complex_script", str(graph),
        "-map", "[outv]", "-map", "[outa]", "-map_chapters", "-1", "-fps_mode", "vfr",
        "-c:v", "libx264", "-threads:v", "4", "-preset", "veryfast", "-crf", "21",
        "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "160k", "-movflags", "+faststart",
        str(output_path),
    ], check=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", type=Path, default=Path("data/input_video.mp4"))
    parser.add_argument("--output", type=Path, default=Path("compressed_video.mp4"))
    parser.add_argument("--report", type=Path, help="Defaults to compression_report.json beside the output")
    modes = parser.add_mutually_exclusive_group()
    modes.add_argument("--remove-segments", type=Path, nargs="+", help="Use these source-time cuts instead of detection")
    modes.add_argument("--opening-end", type=float, help="Override opening end in seconds (0 to skip opening detection)")
    args = parser.parse_args()
    input_path = args.input.resolve()
    output = args.output.resolve()
    report = (args.report or output.with_name("compression_report.json")).resolve()
    if not input_path.is_file():
        parser.error(f"Input video not found: {input_path}. Run from the task workspace or pass --input.")
    if len({input_path, output, report}) != 3:
        parser.error("Input, output video and report must be three distinct paths")
    try:
        duration = get_video_duration(input_path)
        if args.opening_end is not None and not 0 <= args.opening_end < duration:
            raise ValueError("--opening-end must be a time within the input video")
        output.parent.mkdir(parents=True, exist_ok=True)
        report.parent.mkdir(parents=True, exist_ok=True)
        with TemporaryDirectory(prefix=".silence-remover-", dir=output.parent) as temp:
            work = Path(temp)
            proposed = (load_segments(args.remove_segments) if args.remove_segments is not None
                        else detect_segments(input_path, work, args.opening_end))
            cuts = normalize_segments(proposed, duration)
            keep = calculate_keep_segments(cuts, duration)
            if not keep:
                raise ValueError("The proposed cuts would remove the entire input")
            segments = work / "cuts.json"
            segments.write_text(json.dumps({"segments": cuts}))
            removed = math.fsum(cut["duration"] for cut in cuts)
            print(f"Rendering {len(keep)} kept intervals ({len(cuts)} cuts, {removed:.3f}s removed)…", flush=True)
            temp_video = work / "video.mp4"
            process_video(input_path, temp_video, cuts, keep, work)
            with TemporaryDirectory(prefix=".compression-report-", dir=report.parent) as temp_report_dir:
                temp_report = Path(temp_report_dir) / "report.json"
                run_skill("report-generator", "generate_report.py", "--original", input_path,
                          "--compressed", temp_video, "--segments", segments, "--output", temp_report)
                os.replace(temp_video, output)
                os.replace(temp_report, report)
        print(f"Created {output}\nCreated {report}")
    except (OSError, ValueError, TypeError, KeyError, subprocess.CalledProcessError) as exc:
        parser.exit(1, f"Silence removal failed: {exc}\n")


if __name__ == "__main__":
    main()
