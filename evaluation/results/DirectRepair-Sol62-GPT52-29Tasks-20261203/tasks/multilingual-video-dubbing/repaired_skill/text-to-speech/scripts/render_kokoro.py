#!/usr/bin/env python3
"""Render a reviewed cue as native 24 kHz float WAV with a real Kokoro voice pack."""
import argparse
import os
from pathlib import Path

REPO = 'hexgrad/Kokoro-82M'
VOICES = {
    'ja': 'jm_kumo', 'en-us': 'am_michael', 'en': 'am_michael', 'en-gb': 'bm_george',
    'es': 'em_alex', 'fr': 'ff_siwis', 'it': 'im_nicola', 'pt': 'pm_alex',
    'hi': 'hm_omega', 'zh': 'zm_yunxi',
}
CODES = {'en': 'a', 'en-us': 'a', 'en-gb': 'b'}
SMOKE = {
    'ja': 'こんにちは。よろしくお願いします。', 'en': 'Hello. Thanks for listening.',
    'es': 'Hola. Gracias por escuchar.', 'fr': 'Bonjour. Merci de votre attention.',
    'it': 'Ciao. Grazie per aver ascoltato.', 'pt': 'Olá. Obrigado por ouvir.',
    'hi': 'नमस्ते। सुनने के लिए धन्यवाद।', 'zh': '你好。谢谢收听。',
}


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--lang', required=True, help='Kokoro language, e.g. ja or en-gb')
    p.add_argument('--voice', help='Voice ID from the model repository')
    assets = p.add_mutually_exclusive_group()
    assets.add_argument('--voice-pack', type=Path, help='Local, verified .pt voice file for this language')
    assets.add_argument('--voice-archive', type=Path, help='Local kokoro-onnx v1.0 voices-v1.0.bin archive')
    p.add_argument('--model-dir', type=Path, help='Staged directory with config.json and kokoro-v1_0.pth')
    p.add_argument('--fetch', action='store_true', help='Allow fetching missing official model assets')
    p.add_argument('--speed', type=float, default=1.0)
    p.add_argument('--pause-ms', type=int, default=140, help='Pause between lines in the input text file')
    p.add_argument('--out', type=Path, required=True)
    source = p.add_mutually_exclusive_group(required=True)
    source.add_argument('--text-file', type=Path, help='UTF-8 spoken text, no SRT timing lines')
    source.add_argument('--smoke', action='store_true', help='Render a short non-user probe sentence')
    args = p.parse_args()
    lang = args.lang.lower().replace('_', '-')
    lang = lang if lang in VOICES else lang.split('-')[0]
    if lang not in VOICES:
        p.error('No Kokoro voice for this language; select another native TTS engine.')
    if not 0.6 <= args.speed <= 1.6 or not 0 <= args.pause_ms <= 1000:
        p.error('Expected speed in [0.6, 1.6] and pause-ms in [0, 1000].')
    if args.voice and args.voice_pack:
        p.error('Specify either --voice or --voice-pack.')
    if not args.fetch:
        os.environ['HF_HUB_OFFLINE'] = '1'
    os.environ.setdefault('HF_HUB_ETAG_TIMEOUT', '8')
    os.environ.setdefault('HF_HUB_DOWNLOAD_TIMEOUT', '20')
    os.environ.setdefault('HF_HUB_DISABLE_XET', '1')

    import numpy as np
    import soundfile as sf
    import torch
    from huggingface_hub import hf_hub_download
    from kokoro import KModel, KPipeline

    voice = args.voice or VOICES[lang]
    code = CODES.get(lang, lang[0])
    if not args.voice_pack and not voice.startswith(code):
        p.error(f'{voice} does not match the Kokoro language {code}.')
    if not voice.replace('_', '').isalnum():
        p.error('Expected a repository voice ID such as jm_kumo.')
    weight_path = 'kokoro-v1_0.pth'
    voice_path = f'voices/{voice}.pt'

    def asset(name, override=None):
        candidates = [override, args.model_dir / name if args.model_dir else None]
        for path in candidates:
            if path and path.is_file():
                return str(path)
        if override:
            raise RuntimeError(f'Local voice pack not found: {override}')
        try:
            return hf_hub_download(REPO, name, local_files_only=True)
        except Exception as exc:
            if not args.fetch:
                raise RuntimeError(f'Missing {REPO}/{name}. Stage it locally or use --fetch if connected.') from exc
        return hf_hub_download(REPO, name)

    try:
        if args.voice_archive:
            with np.load(args.voice_archive, allow_pickle=False) as archive:
                if voice not in archive:
                    raise ValueError(f'{voice} is absent from {args.voice_archive}.')
                pack = torch.tensor(archive[voice], dtype=torch.float32)
        else:
            voice_file = asset(voice_path, args.voice_pack)
            pack = torch.load(voice_file, map_location='cpu', weights_only=True)
        if torch.is_tensor(pack) and pack.ndim == 2 and pack.shape[1] == 256:
            pack = pack.unsqueeze(1)
        config, weights = asset('config.json'), asset(weight_path)
        torch.set_num_threads(min(4, os.cpu_count() or 1))
        if not torch.is_tensor(pack) or pack.ndim != 3 or pack.shape[1:] != (1, 256) or not torch.isfinite(pack).all() or not pack.abs().any():
            raise ValueError('Invalid Kokoro v1 voice pack.')
        model = KModel(repo_id=REPO, config=config, model=weights).eval()
        pipeline = KPipeline(lang_code=code, repo_id=REPO, model=False)
        text = SMOKE[lang.split('-')[0]] if args.smoke else args.text_file.read_text(encoding='utf-8-sig')
        lines = [line.strip() for line in text.splitlines() if line.strip()]
        if not lines:
            raise ValueError('No spoken text.')
        parts = []
        for line in lines:
            if len(line) > 400:
                raise ValueError('Split long utterances at natural clause/sentence boundaries.')
            # Generate phonemes without the default non-English pipeline's silent 510-token truncation.
            if code in ('a', 'b'):
                _, tokens = pipeline.g2p(line)
                ps = pipeline.tokens_to_ps(tokens)
            else:
                ps, _ = pipeline.g2p(line)
            unknown = set(ps) - model.vocab.keys()
            if unknown or not ps.strip() or len(ps) > min(510, len(pack)):
                raise ValueError(f'Invalid phonemes for {line!r} (unknown={sorted(unknown)}, length={len(ps)}). Check pronunciation or split the line.')
            wave = KPipeline.infer(model, ps, pack, args.speed).audio.numpy()
            peak = float(np.max(np.abs(wave), initial=0))
            if not np.isfinite(wave).all() or peak < 0.001 or peak > 2 or len(wave) < 2400:
                raise ValueError(f'Unexpected waveform for {line!r} (peak={peak}). Check voice compatibility.')
            print(f'{len(wave)/24000:.3f}s  {line}  [{ps}]')
            if parts:
                parts.append(np.zeros(24 * args.pause_ms, dtype=np.float32))
            parts.append(wave)
        wave = np.concatenate(parts)
        args.out.parent.mkdir(parents=True, exist_ok=True)
        sf.write(args.out, wave, 24000, subtype='FLOAT')
        print(f'Raw take: {args.out} ({len(wave)/24000:.3f}s at 24000 Hz)')
    except (RuntimeError, ValueError, OSError, ImportError) as exc:
        p.exit(1, f'Kokoro render unavailable: {exc}\n')


if __name__ == '__main__':
    main()
