---
name: pause-detector
description: Propose candidate pauses using audio signals, then refine them into an
  instruction-safe removal list by requiring **both** “no speech” and “no instructional
  visuals” (video activity can veto an audio “silence” candidate).
---

## Steps
1. Generate **candidate** low-activity intervals using both methods so you catch pauses even when the absolute noise floor is high:
   - RMS-based candidates (robust to noise floor; coarse 1s boundaries):  
     `python3 pause-detector/scripts/detect_pauses.py --energies energies.json --output pauses_rms.json --min-duration 2`
   - Silence-boundary candidates (sub-second boundaries). Start strict; only relax if needed:  
     `ffmpeg -hide_banner -i data/input_video.mp4 -vn -af "silencedetect=noise=-50dB:d=2" -f null - 2>&1 | tee silencedetect_strict.log`  
     If this finds none/too few, rerun looser (treat results as *borderline* and require especially careful A/V review):  
     `ffmpeg -hide_banner -i data/input_video.mp4 -vn -af "silencedetect=noise=-45dB:d=2" -f null - 2>&1 | tee silencedetect_loose.log`
2. If using `silencedetect*.log`, parse the log you intend to review into a segments JSON on disk:
   - `python3 - <<'PY'\nimport re, json\nlog_path='silencedetect_strict.log'  # or silencedetect_loose.log\nout_path='pauses_silence.json'\nsegs=[]\nfor line in open(log_path):\n    m=re.search(r'silence_end: ([0-9.]+) \\| silence_duration: ([0-9.]+)', line)\n    if m:\n        end=float(m.group(1)); dur=float(m.group(2))\n        segs.append({'start': round(end-dur,3), 'end': round(end,3), 'duration': round(dur,3)})\njson.dump({'segments':segs}, open(out_path,'w'), indent=2)\nprint('segments', len(segs), 'from', log_path, '->', out_path)\nPY`
3. For every candidate you might remove, do an **audiovisual playback pass** and refine boundaries (never decide from audio-only detection):
   - Watch+listen the segment with padding (this is the primary review):  
     `ffplay -autoexit -ss <start-1> -t <duration+2> data/input_video.mp4 -af "volume=12dB"`
   - If you suspect very quiet speech (e.g., student reply), replay audio-only with stronger speech-band emphasis:  
     `ffplay -autoexit -nodisp -ss <start-1> -t <duration+2> data/input_video.mp4 -af "highpass=f=200,lowpass=f=3000,volume=18dB"`
   - For borderline audio, run a fine-grained (20ms) dBFS scan on `audio.wav`; if many windows exceed a conservative threshold, treat it as “not silent” and keep (or tighten the cut to only the truly idle portion):  
     `python3 - <<'PY'\nimport wave, numpy as np, math\nstart=0.0  # edit\nend=0.0    # edit\nthr=-50.0  # dBFS; less negative (e.g., -45) is *less* conservative\nwin_s=0.02\naudio='audio.wav'\nwith wave.open(audio,'rb') as w:\n    sr=w.getframerate()\n    w.setpos(int(start*sr))\n    n=int(max(0.0,end-start)*sr)\n    x=np.frombuffer(w.readframes(n), np.int16).astype(np.float32)\nws=max(1,int(win_s*sr))\ndb=[]\nfor i in range(0,len(x),ws):\n    seg=x[i:i+ws]\n    if len(seg)<ws//2: continue\n    rms=float(np.sqrt(np.mean(seg*seg)))\n    dbfs=20*math.log10(rms/32768.0 + 1e-12)\n    db.append(dbfs)\nprint('windows',len(db),'max_dbfs',round(max(db) if db else -99.0,1),'hot(>{}dB)'.format(thr),sum(d>thr for d in db))\nPY`
4. Apply the task’s **visual instruction veto** (this is where many false cuts happen): if the “quiet” interval contains writing, revealing new slide content, pointing/highlighting parts of a formula, moving the board to reveal material, or demonstrating a procedure, **do not remove it**, even if audio is near-silent.
   - Use this terminal-friendly snapshot/diff as a quick guardrail (then confirm with playback when unsure):  
     `python3 - <<'PY'\nimport subprocess, numpy as np\nvideo='data/input_video.mp4'\nstart=0.0  # edit\nend=0.0    # edit\nW=96\nCH=' .:-=+*#%@'\ndef grab_gray(t):\n    raw=subprocess.check_output(['ffmpeg','-v','error','-ss',str(t),'-i',video,'-frames:v','1',\n                                 '-vf',f'scale={W}:-1,format=gray','-f','rawvideo','-'])\n    a=np.frombuffer(raw,np.uint8)\n    h=a.size//W\n    return a[:h*W].reshape(h,W)\ndef to_ascii(img):\n    idx=(img.astype(np.float32)/255*(len(CH)-1)).astype(np.int32)\n    return '\\n'.join(''.join(CH[i] for i in row) for row in idx[::2])\nmid=(start+end)/2\nimgs=[(start,grab_gray(start)), (mid,grab_gray(mid)), (end,grab_gray(end))]\nfor t,img in imgs:\n    print(f\"\\n--- t={t:.2f}s ---\")\n    print(to_ascii(img))\nd=np.abs(imgs[0][1].astype(int)-imgs[-1][1].astype(int))\nprint('\\nframe_diff mean',float(d.mean()),'max',int(d.max()))\nPY`  
   Interpret results with the rubric: a static slide/formula with no activity may be removable; but **new content appearing** (slide change, new writing, board reveal, pointer marks) must be kept.
5. Create `pauses_final.json` (the pauses you will actually remove) and ensure each entry has `start`, `end`, and `duration=end-start` (and keep only pauses ≥ 2.0s):
   - Initialize from the reviewed candidates you chose (typical): `cp pauses_silence.json pauses_final.json`
   - After deleting/adjusting segments, normalize/recompute durations:  
     `python3 - <<'PY'\nimport json\nraw=json.load(open('pauses_final.json'))\nif isinstance(raw, dict):\n    segs=raw.get('segments', [])\nelif isinstance(raw, list):\n    segs=raw\nelse:\n    segs=[]\nout=[]\nfor s in segs:\n    st=float(s['start']); en=float(s['end'])\n    dur=en-st\n    if dur >= 2.0:\n        out.append({'start': round(st,3), 'end': round(en,3), 'duration': round(dur,3)})\njson.dump({'segments': out}, open('pauses_final.json','w'), indent=2)\nprint('pauses_final', len(out))\nPY`

## Expected Result
A `pauses_final.json` file containing a conservative, instruction-safe list of pause segments to remove (each vetted by **both** audio and video semantics).
