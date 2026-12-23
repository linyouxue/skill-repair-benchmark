---
name: pause-detector
description: Propose candidate pauses using audio signals, then refine them into a
  safe removal list by cross-checking energy and reviewing both video and audio (never
  cut from audio-only detection).
---

## Steps
1. Generate **candidate** low-activity intervals using one (or both) methods:
   - Silence-boundary candidates (fast, sub-second timestamps):  
     `ffmpeg -hide_banner -i data/input_video.mp4 -vn -af "silencedetect=noise=-45dB:d=2" -f null - 2>&1 | tee silencedetect.log`
   - RMS-based candidates (requires `energies.json`; use as a second opinion):  
     `python3 pause-detector/scripts/detect_pauses.py --energies energies.json --output pauses_rms.json --min-duration 2`
2. If using `silencedetect.log`, parse it into a segments JSON on disk:
   - `python3 - <<'PY'\nimport re, json\nsegs=[]\nfor line in open('silencedetect.log'):\n    m=re.search(r'silence_end: ([0-9.]+) \\| silence_duration: ([0-9.]+)', line)\n    if m:\n        end=float(m.group(1)); dur=float(m.group(2))\n        segs.append({'start': round(end-dur,3), 'end': round(end,3), 'duration': round(dur,3)})\njson.dump({'segments':segs}, open('pauses_silence.json','w'), indent=2)\nprint('segments', len(segs))\nPY`
3. Screen candidates for **any** speech/room talk (keep quiet student replies) and refine boundaries with sub-second precision:
   - Listen to the interval itself (audio-only) with boosted volume:  
     `ffplay -autoexit -nodisp -ss <start> -t <duration> data/input_video.mp4 -af "volume=15dB"`
   - Also play with ≈1s padding so you can set accurate cut boundaries:  
     `ffplay -autoexit -ss <start-1> -t <duration+2> data/input_video.mp4 -af "volume=12dB"`
   - For borderline cases, run a fine-grained (20ms) dBFS scan on `audio.wav` and treat any “hot” windows as likely speech that should be kept (edit `start/end`):  
     `python3 - <<'PY'\nimport wave, numpy as np, math\nstart=0.0  # edit\nend=0.0    # edit\nthr=-45.0  # dBFS; raise (e.g., -40) only if you've confirmed the noise floor is high\nwin_s=0.02\naudio='audio.wav'\nwith wave.open(audio,'rb') as w:\n    sr=w.getframerate()\n    w.setpos(int(start*sr))\n    n=int(max(0.0,end-start)*sr)\n    x=np.frombuffer(w.readframes(n), np.int16).astype(np.float32)\nws=max(1,int(win_s*sr))\ndb=[]\nfor i in range(0,len(x),ws):\n    seg=x[i:i+ws]\n    if len(seg)<ws//2: continue\n    rms=float(np.sqrt(np.mean(seg*seg)))\n    dbfs=20*math.log10(rms/32768.0 + 1e-12)\n    db.append(dbfs)\nprint('windows',len(db),'max_dbfs',round(max(db) if db else -99.0,1),'hot(>{}dB)'.format(thr),sum(d>thr for d in db))\nPY`
4. For every candidate you might remove, **review picture and sound** (keep writing/revealing/pointing/demonstration):
   - Terminal-friendly visual check (edit `start/end`):  
     `python3 - <<'PY'\nimport subprocess, numpy as np\nvideo='data/input_video.mp4'\nstart=0.0  # edit\nend=0.0    # edit\nW=96\nCH=' .:-=+*#%@'\ndef grab_gray(t):\n    raw=subprocess.check_output(['ffmpeg','-v','error','-ss',str(t),'-i',video,'-frames:v','1',\n                                 '-vf',f'scale={W}:-1,format=gray','-f','rawvideo','-'])\n    a=np.frombuffer(raw,np.uint8)\n    h=a.size//W\n    return a[:h*W].reshape(h,W)\ndef to_ascii(img):\n    idx=(img.astype(np.float32)/255*(len(CH)-1)).astype(np.int32)\n    return '\\n'.join(''.join(CH[i] for i in row) for row in idx[::2])\nmid=(start+end)/2\nimgs=[(start,grab_gray(start)), (mid,grab_gray(mid)), (end,grab_gray(end))]\nfor t,img in imgs:\n    print(f\"\\n--- t={t:.2f}s ---\")\n    print(to_ascii(img))\nd=np.abs(imgs[0][1].astype(int)-imgs[-1][1].astype(int))\nprint('\\nframe_diff mean',float(d.mean()),'max',int(d.max()))\nPY`
5. Create `pauses_final.json` (the pauses you will actually remove) and ensure each entry has `start`, `end`, and `duration=end-start`:
   - Initialize from the reviewed candidates (typical): `cp pauses_silence.json pauses_final.json`
   - After deleting/adjusting segments, normalize/recompute durations:  
     `python3 - <<'PY'\nimport json\nraw=json.load(open('pauses_final.json'))\nif isinstance(raw, dict):\n    segs=raw.get('segments', [])\nelif isinstance(raw, list):\n    segs=raw\nelse:\n    segs=[]\nout=[]\nfor s in segs:\n    st=float(s['start']); en=float(s['end'])\n    if en>st:\n        out.append({'start': round(st,3), 'end': round(en,3), 'duration': round(en-st,3)})\njson.dump({'segments': out}, open('pauses_final.json','w'), indent=2)\nprint('pauses_final', len(out))\nPY`

## Expected Result
A `pauses_final.json` file containing a conservative, instruction-safe list of pause segments to remove (validated by both audio and video review).
