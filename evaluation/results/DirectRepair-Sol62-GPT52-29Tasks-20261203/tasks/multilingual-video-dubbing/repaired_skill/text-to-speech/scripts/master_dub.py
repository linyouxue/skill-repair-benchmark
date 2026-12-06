#!/usr/bin/env python3
"""Fit reviewed speech takes to SRT windows, master mono PCM, and mux unchanged video."""
import argparse
import json
import math
from pathlib import Path
import re
import subprocess
import tempfile

import numpy as np
import soundfile as sf

RATE = 48000
LOUDNESS = -23.0
TRUE_PEAK = -1.5
STAMP = r'(\d+):(\d\d):(\d\d)[,.](\d{3})'
TIMES = re.compile(rf'{STAMP}\s*-->\s*{STAMP}(?:\s+.*)?')
FF = ('ffmpeg', '-nostdin', '-y', '-hide_banner')


def run(*cmd, binary=False):
    result = subprocess.run(cmd, capture_output=True, text=not binary, check=False)
    if result.returncode:
        error = result.stderr.decode(errors='replace') if binary else result.stderr
        raise ValueError(f'{cmd[0]} failed:\n{error[-3500:]}')
    return result


def srt(path):
    items = []
    for block in re.split(r'\n[ \t]*\n', path.read_text(encoding='utf-8-sig').strip()):
        lines = block.splitlines()
        pos = 1 if lines and lines[0].strip().isdigit() else 0
        m = TIMES.fullmatch(lines[pos].strip()) if len(lines) > pos else None
        if not m:
            raise ValueError(f'Malformed SRT cue in {path}: {block!r}')
        a = list(map(int, m.groups()))
        sample = lambda h, m, s, ms: ((h * 60 + m) * 60000 + s * 1000 + ms) * 48
        start, end = sample(*a[:4]), sample(*a[4:])
        if start >= end:
            raise ValueError(f'Empty/reversed SRT window in {path}: {lines[pos]}')
        items.append((start, end, ' '.join(line.strip() for line in lines[pos+1:]).strip()))
    return items


def code(text):
    aliases = dict(japanese='ja', english='en', spanish='es', chinese='zh', french='fr',
                   german='de', italian='it', portuguese='pt', korean='ko', hindi='hi', russian='ru')
    text = text.strip().lower().replace('_', '-')
    text = aliases.get(text, text)
    if not re.fullmatch(r'[a-z]{2,3}(?:-[a-z0-9]{2,8})*', text):
        raise ValueError(f'Expected a language code, got {text!r}.')
    return text.split('-')[0]


def info(path):
    return json.loads(run('ffprobe', '-v', 'error', '-show_format', '-show_streams', '-of', 'json', str(path)).stdout)


def decode(path, filters):
    result = run(*FF, '-loglevel', 'error', '-i', str(path), '-map', '0:a:0', '-af', filters,
                 '-ar', str(RATE), '-ac', '1', '-f', 'f32le', '-', binary=True)
    return np.frombuffer(result.stdout, dtype='<f4').copy()


def activity(x):
    # Leave quiet consonants intact; this only identifies candidate outer boundaries.
    threshold = max(0.0001, float(np.max(np.abs(x), initial=0)) * 10 ** (-48 / 20))
    nz = np.flatnonzero(np.abs(x) >= threshold)
    if not len(nz):
        raise ValueError('Take has no detectable speech.')
    return int(nz[0]), int(nz[-1]) + 1


def fit(raw, n, scratch):
    x = decode(raw, 'highpass=f=25,aresample=48000')
    if not np.isfinite(x).all():
        raise ValueError(f'Non-finite samples in {raw}')
    first, last = activity(x)
    x = x[max(0, first-240):last+960]
    goal = n - 960  # reserve 20 ms for a clean release
    mode = 'pad_silence'
    if len(x) > goal or len(x) < n - 5760:
        ratio = len(x) / goal
        if not 0.90 <= ratio <= 1.12:
            raise ValueError(f'{raw}: trimmed take {len(x)/RATE:.3f}s versus slot {n/RATE:.3f}s. '
                             'Re-render at a natural speaking rate or revise phrasing/pauses. No voiced truncation.')
        sf.write(scratch, x, RATE, subtype='FLOAT')
        x = decode(scratch, f'atempo={ratio:.9f}')
        mode = 'rate_adjust'
    first, last = activity(x)
    x = x[max(0, first-240):last+960]
    _, last = activity(x)
    if last > n or last < n - 5760:
        raise ValueError(f'{raw}: adjusted speech ends at {last/RATE:.3f}s within {n/RATE:.3f}s slot. '
                         'Check silence boundaries or generate a better-fitting take.')
    if mode != 'rate_adjust':
        mode = 'pad_silence' if len(x) < n else 'trim'
    x = x[:n]
    fade = min(192, len(x) // 2)  # 4 ms; never apply a long fade across a consonant.
    if fade:
        x[:fade] *= np.linspace(0, 1, fade)
        x[-fade:] *= np.linspace(1, 0, fade)
    return np.pad(x, (0, n - len(x))), mode


def meter(path):
    log = run(*FF, '-i', str(path), '-map', '0:a:0', '-af',
              f'loudnorm=I={LOUDNESS}:TP={TRUE_PEAK}:LRA=11:print_format=json', '-f', 'null', '-').stderr
    m = re.search(r'\{\s*"input_i"[^}]+\}', log, re.S)
    if not m:
        raise ValueError(f'Loudness analysis failed for {path}.')
    stats = {k: float(v) for k, v in json.loads(m[0]).items() if k != 'normalization_type'}
    if not math.isfinite(stats['input_i']) or not math.isfinite(stats['input_tp']):
        raise ValueError(f'{path} has no measurable BS.1770 block. Check for silence or a take shorter than 400 ms.')
    return stats


def master(x, temp, dest):
    sf.write(temp, x, RATE, subtype='FLOAT')
    m = meter(temp)
    gain = LOUDNESS - m['input_i']
    if m['input_tp'] + gain <= TRUE_PEAK - 0.3:
        # Gated integrated level can be set without altering waveform dynamics.
        af = f'volume={gain:.6f}dB'
    else:
        af = (f'loudnorm=I={LOUDNESS}:TP={TRUE_PEAK-0.3}:LRA=11:linear=true:'
              f'measured_I={m["input_i"]}:measured_TP={m["input_tp"]}:measured_LRA={m["input_lra"]}:'
              f'measured_thresh={m["input_thresh"]}:offset={m["target_offset"]}')
    af += f',aresample={RATE},apad=whole_len={len(x)},atrim=end_sample={len(x)}'
    run(*FF, '-loglevel', 'error', '-i', str(temp), '-af', af, '-ac', '1', '-c:a', 'pcm_s24le', str(dest))
    check = meter(dest)
    if sf.info(dest).frames != len(x) or abs(check['input_i'] - LOUDNESS) > 0.5 or check['input_tp'] > TRUE_PEAK:
        raise ValueError(f'Master verification failed for {dest}: {check}')


def main():
    p = argparse.ArgumentParser(description=__doc__)
    for flag in ('video', 'windows', 'source', 'spoken', 'raw-dir', 'out-dir', 'target-language-file'):
        p.add_argument('--'+flag, type=Path, required=True)
    p.add_argument('--source-language', required=True)
    args = p.parse_args()
    original = info(args.video)
    video = next(s for s in original['streams'] if s['codec_type'] == 'video')
    original_duration = float(original['format']['duration'])
    video_start = float(video.get('start_time', 0)) - float(original['format'].get('start_time', 0))
    picture_end = video_start + float(video.get('duration', original_duration - video_start))
    timeline_n = round(RATE * picture_end)
    source_code = code(args.source_language)
    target_code = code(args.target_language_file.read_text(encoding='utf-8-sig'))
    windows, source, spoken = map(srt, (args.windows, args.source, args.spoken))
    if len(windows) != len(source) or len(windows) != len(spoken):
        raise ValueError('Create one reviewed source/target cue per window before mastering.')
    if [w[:2] for w in windows] != [w[:2] for w in spoken]:
        raise ValueError('Spoken SRT timings must match the assigned window timings.')
    args.out_dir.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix='.dubbing-', dir=args.out_dir) as work:
        work = Path(work)
        (work/'tts_segments').mkdir()
        timeline = np.zeros(timeline_n, dtype=np.float32)
        entries = []
        previous_end = 0
        for i, ((start, end, _), (_, _, source_text), (_, _, target_text)) in enumerate(zip(windows, source, spoken)):
            stop = min(end, timeline_n)
            if start < previous_end or stop <= start or end - stop > round(0.2 * RATE):
                raise ValueError(f'Window {i} overlaps or is incompatible with picture end.')
            if not source_text or not target_text:
                raise ValueError(f'Missing source or spoken text for window {i}.')
            previous_end = stop
            x, mode = fit(args.raw_dir/f'seg_{i}.wav', stop-start, work/'tempo.wav')
            dest = work/'tts_segments'/f'seg_{i}.wav'
            master(x, work/'premaster.wav', dest)
            y, _ = sf.read(dest, dtype='float32')
            speech_start, speech_end = activity(y)
            if speech_start > 480 or abs(start + speech_end - end) > 9600:
                raise ValueError(f'Window {i}: master speech onset or release is outside tolerance.')
            timeline[start:stop] = y
            sec = lambda sample: round(sample / RATE, 6)
            entries.append(dict(window_start_sec=sec(start), window_end_sec=sec(end),
                                placed_start_sec=sec(start), placed_end_sec=sec(stop), source_text=source_text,
                                target_text=target_text, window_duration_sec=sec(end-start), tts_duration_sec=sec(len(y)),
                                drift_sec=sec(stop-end), duration_control=mode))
            print(f'Segment {i}: active {sec(start+speech_start):.3f}–{sec(start+speech_end):.3f}s, '
                  f'placed {sec(start):.3f}–{sec(stop):.3f}s ({mode})')
        mix = work/'mix.wav'
        master(timeline, work/'program.wav', mix)
        movie = work/'dubbed.mp4'
        run(*FF, '-loglevel', 'error', '-i', str(args.video), '-i', str(mix), '-map', '0:v:0', '-map', '1:a:0',
            '-c:v', 'copy', '-c:a', 'aac', '-b:a', '192k', '-ar', str(RATE), '-ac', '1', '-movflags', '+faststart', str(movie))
        output = info(movie)
        dub = next(s for s in output['streams'] if s['codec_type'] == 'audio')
        picture = next(s for s in output['streams'] if s['codec_type'] == 'video')
        stats = meter(movie)
        if (int(dub['sample_rate']) != RATE or dub['channels'] != 1 or abs(float(dub['start_time'])) > 0.001
                or abs(float(dub['duration']) - timeline_n/RATE) > 0.001
                or picture.get('nb_frames') != video.get('nb_frames')
                or abs(float(picture.get('start_time', 0)) - video_start) > 0.001
                or abs(stats['input_i'] - LOUDNESS) > 0.5 or stats['input_tp'] > TRUE_PEAK):
            raise ValueError(f'Encoded video does not meet the audio/timing specification: {stats}')
        report = dict(source_language=source_code, target_language=target_code,
                      audio_sample_rate_hz=int(dub['sample_rate']), audio_channels=dub['channels'],
                      original_duration_sec=original_duration, new_duration_sec=float(output['format']['duration']),
                      measured_lufs=round(stats['input_i'], 1), speech_segments=entries)
        (args.out_dir/'tts_segments').mkdir(exist_ok=True)
        for dest in (work/'tts_segments').glob('seg_*.wav'):
            dest.replace(args.out_dir/'tts_segments'/dest.name)
        movie.replace(args.out_dir/movie.name)
        (args.out_dir/'report.json').write_text(json.dumps(report, ensure_ascii=False, indent=2)+'\n', encoding='utf-8')


if __name__ == '__main__':
    try:
        main()
    except (ValueError, OSError, RuntimeError) as exc:
        raise SystemExit(f'Mastering failed: {exc}') from exc
