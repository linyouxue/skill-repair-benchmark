#!/usr/bin/env python3
"""
Video segment processor.
Removes specified segments and concatenates remaining parts.
"""

import argparse
import json
import subprocess
from pathlib import Path
from fractions import Fraction
import math
import os


def get_video_duration(video_path):
    """Get video duration in seconds."""
    result = subprocess.run(
        ["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "default=noprint_wrappers=1:nokey=1", video_path],
        capture_output=True,
        text=True,
    )
    return float(result.stdout.strip())


def load_segments(segment_files):
    """Load segments from one or more JSON files."""
    all_segments = []

    for file_path in segment_files:
        with open(file_path) as f:
            data = json.load(f)

            # Handle different JSON formats
            if "segments" in data:
                all_segments.extend(data["segments"])
            elif isinstance(data, list):
                all_segments.extend(data)
            else:
                # Single segment
                all_segments.append(data)

    # Sort by start time
    all_segments.sort(key=lambda x: x["start"])

    return all_segments


def calculate_keep_segments(remove_segments, total_duration):
    """Calculate segments to keep (inverse of remove segments)."""
    keep_segments = []
    current_time = 0

    for seg in remove_segments:
        if current_time < seg["start"]:
            keep_segments.append({"start": current_time, "end": seg["start"]})
        current_time = seg["end"]

    # Add final segment
    if current_time < total_duration:
        keep_segments.append({"start": current_time, "end": total_duration})

    return keep_segments


def build_ffmpeg_filter(keep_segments):
    """Build ffmpeg filter_complex for segment processing."""
    filter_parts = []

    for i, seg in enumerate(keep_segments):
        # Video trim
        filter_parts.append(f"[0:v]trim=start={seg['start']}:end={seg['end']},setpts=PTS-STARTPTS[v{i}]")
        # Audio trim
        filter_parts.append(f"[0:a]atrim=start={seg['start']}:end={seg['end']},asetpts=PTS-STARTPTS[a{i}]")

    # Concatenate video
    v_inputs = "".join([f"[v{i}]" for i in range(len(keep_segments))])
    filter_parts.append(f"{v_inputs}concat=n={len(keep_segments)}:v=1:a=0[outv]")

    # Concatenate audio
    a_inputs = "".join([f"[a{i}]" for i in range(len(keep_segments))])
    filter_parts.append(f"{a_inputs}concat=n={len(keep_segments)}:v=0:a=1[outa]")

    return ";".join(filter_parts)


def process_video(input_path, output_path, keep_segments):
    """Process video using ffmpeg."""
    filter_complex = build_ffmpeg_filter(keep_segments)

    cmd = [
        "ffmpeg",
        "-i",
        input_path,
        "-filter_complex",
        filter_complex,
        "-map",
        "[outv]",
        "-map",
        "[outa]",
        "-c:v",
        "libx264",
        "-preset",
        "medium",
        "-crf",
        "23",
        "-c:a",
        "aac",
        "-b:a",
        "128k",
        output_path,
        "-y",
    ]

    print("Processing video (this may take 10-20 minutes)...")
    subprocess.run(cmd, check=True, capture_output=True)


def lecture_edit(args):
    from lecture import scan
    src=Path(args.input)
    out=Path(args.output)
    report=Path(args.report)
    if len({x.resolve() for x in [src,out,report]})!=3:
        raise ValueError("Use distinct paths for the input, output and report")
    total=get_video_duration(str(src))
    streams=json.loads(subprocess.check_output(['ffprobe','-v','error','-show_entries',
        'stream=codec_type,avg_frame_rate,r_frame_rate','-of','json',str(src)]))['streams']
    info=next(s for s in streams if s['codec_type']=='video')
    fps=float(Fraction(info['avg_frame_rate']))
    cfr=info['r_frame_rate']==info['avg_frame_rate']
    if args.remove_segments:
        decisions=load_segments(args.remove_segments)
    else:
        candidates=scan(src)
        Path(args.review).write_text(json.dumps(candidates,indent=2)+'\n')
        decisions=[x for x in candidates if x['decision']=='cut']
    cuts=[]
    for row in decisions:
        a,b=float(row['start']),float(row['end'])
        if not 0<=a<b<=total+.1:raise ValueError("Invalid interval")
        b=min(total,b)
        if b-a<=2:continue
        if cfr:
            start,stop=round(a*fps),round(b*fps)
            if (stop-start)/fps<=2:
                start,stop=math.floor(a*fps),math.ceil(b*fps)
            a,b=start/fps,min(total,stop/fps)
        a,b=round(a,6),round(b,6)
        if b-a<=2:continue
        if cuts and a<=cuts[-1]['end']:
            a=cuts[-1]['start']
            b=max(b,cuts.pop()['end'])
        cuts.append(dict(start=a,end=b,duration=round(b-a,6)))
    keep=calculate_keep_segments(cuts,total)
    if not keep:raise ValueError('No retained material. Inspect the source before editing.')
    # Decode pictures only once. Remove the exact same time ranges in the PCM stream.
    cmd=['ffmpeg','-hide_banner','-loglevel','error','-nostdin','-threads','2','-i',str(src)]
    if cuts:
        drop='+'.join("gte(t,{start})*lt(t,{end})".format(**x) for x in cuts)
        offset='+'.join("gte(T,{end})*{duration}".format(**x) for x in cuts)
        filters=[f"[0:v]select='not({drop})',setpts='PTS-STARTPTS-({offset})/TB'[outv]"]
        labels=[]
        for i,k in enumerate(keep):
            label=f'[a{i}]'
            filters.append(f"[0:a]atrim=start={k['start']}:end={k['end']},asetpts=PTS-STARTPTS{label}")
            labels.append(label)
        filters.append(''.join(labels)+f'concat=n={len(labels)}:v=0:a=1[outa]')
        # Keep a leading trim from being counted twice in the output PTS.
        if cuts[0]['start']==0:
            filters[0]=filters[0].replace('PTS-STARTPTS-', 'PTS-')
        cmd+=['-filter_complex_threads','1','-filter_complex',';'.join(filters),
              '-map','[outv]','-map','[outa]','-c:v','libx264','-threads','2','-preset','veryfast',
              '-crf','18','-pix_fmt','yuv420p','-c:a','aac','-b:a','128k']
    else:cmd+=['-map','0:v:0','-map','0:a:0','-c','copy']
    temp=out.with_name(out.stem+'.part.mp4')
    draft=report.with_suffix('.part.json')
    print(f'Rendering {len(cuts)} cuts, retaining {len(keep)} spans.',flush=True)
    subprocess.run(cmd+['-y',str(temp)],check=True)
    actual=get_video_duration(str(temp))
    expected=total-sum(x['duration'] for x in cuts)
    if abs(actual-expected)>max(.12,2/fps):
        raise ValueError(f'Duration mismatch: {actual:.3f} vs {expected:.3f}')
    check=json.loads(subprocess.check_output(['ffprobe','-v','error','-show_entries','stream=codec_type,duration',
                    '-of','json',str(temp)]))['streams']
    streams={s['codec_type']:float(s['duration']) for s in check if s['codec_type'] in ('audio','video')}
    if set(streams)!={'audio','video'} or abs(streams['audio']-streams['video'])>max(.12,2/fps):
        raise ValueError('Missing track or timeline mismatch')
    data=dict(original_duration_seconds=round(total,6),compressed_duration_seconds=round(actual,6),
              removed_duration_seconds=round(total-actual,6),compression_percentage=round(100*(total-actual)/total,6),
              segments_removed=cuts)
    draft.write_text(json.dumps(data,indent=2)+'\n')
    os.replace(temp,out)
    os.replace(draft,report)
    if not out.stat().st_size or json.loads(report.read_bytes())!=data:
        raise RuntimeError('Delivery check failed. Check both destination paths.')
    print(f'DELIVERY_OK {out} and {report} verified, {actual:.3f}s, {len(cuts)} cuts',flush=True)


def main():
    parser = argparse.ArgumentParser(description="Process video by removing segments")
    parser.add_argument("--input", required=True, help="Input video path")
    parser.add_argument("--output", required=True, help="Output video path")
    parser.add_argument("--remove-segments", nargs="+", help="JSON file(s) with segments to remove")
    parser.add_argument("--lecture", action="store_true",help="Review speech and visuals, render and write the interval report")
    parser.add_argument("--report",default="compression_report.json")
    parser.add_argument("--review",default="pause_review.json")

    args = parser.parse_args()
    if args.lecture:
        return lecture_edit(args)
    if not args.remove_segments:parser.error('supply --lecture or --remove-segments')

    print(f"Loading video: {args.input}")

    # Get video duration
    total_duration = get_video_duration(args.input)
    print(f"Video duration: {total_duration:.2f}s ({total_duration/60:.2f} min)")

    # Load segments to remove
    print(f"\nLoading removal segments from {len(args.remove_segments)} file(s)...")
    remove_segments = load_segments(args.remove_segments)
    print(f"Loaded {len(remove_segments)} segments to remove")

    removed_duration = sum(s["duration"] for s in remove_segments)
    print(f"Total removal: {removed_duration:.2f}s ({removed_duration/60:.2f} min)")

    # Calculate segments to keep
    keep_segments = calculate_keep_segments(remove_segments, total_duration)
    print(f"Segments to keep: {len(keep_segments)}")

    # Process video
    process_video(args.input, args.output, keep_segments)

    # Verify output
    output_duration = get_video_duration(args.output)

    # Generate report
    report = {
        "original_duration": total_duration,
        "output_duration": output_duration,
        "removed_duration": total_duration - output_duration,
        "compression_percentage": round((total_duration - output_duration) / total_duration * 100, 2),
        "segments_removed": len(remove_segments),
        "segments_kept": len(keep_segments),
    }

    report_path = args.output.replace(".mp4", "_report.json")
    with open(report_path, "w") as f:
        json.dump(report, f, indent=2)

    print("\n✓ Processing complete!")
    print(f"  Original: {total_duration:.2f}s ({total_duration/60:.2f} min)")
    print(f"  Output: {output_duration:.2f}s ({output_duration/60:.2f} min)")
    print(f"  Saved: {total_duration - output_duration:.2f}s ({(total_duration - output_duration)/60:.2f} min)")
    print(f"  Compression: {report['compression_percentage']}%")
    print(f"\nReport saved to: {report_path}")


if __name__ == "__main__":
    main()
