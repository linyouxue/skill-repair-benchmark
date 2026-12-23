---
name: segment-combiner
description: Combine multiple segment JSON outputs into one sorted, non-overlapping
  removal list suitable for ffmpeg trimming.
---

## Steps
1. Combine all removal sources you decided to use (pass one or more files), e.g. opening + pauses:
   - `python3 segment-combiner/scripts/combine_segments.py --segments silence.json pauses_final.json --output combined_segments.json`  
   If you are not removing an opening, you can just combine pauses:  
   - `python3 segment-combiner/scripts/combine_segments.py --segments pauses_final.json --output combined_segments.json`
2. Merge overlaps/true-adjacencies and recompute durations (the provided combiner does not merge):
   - `python3 - <<'PY'\nimport json\nEPS=1e-6\nsegs=sorted(json.load(open('combined_segments.json'))['segments'], key=lambda s: float(s['start']))\nmerged=[]\nfor s in segs:\n    st=float(s['start']); en=float(s['end'])\n    if not merged or st > merged[-1]['end'] + EPS:\n        merged.append({'start': st, 'end': en})\n    else:\n        merged[-1]['end']=max(merged[-1]['end'], en)\nfor m in merged:\n    m['start']=round(m['start'],3)\n    m['end']=round(m['end'],3)\n    m['duration']=round(m['end']-m['start'],3)\njson.dump({'segments': merged}, open('segments_merged.json','w'), indent=2)\nprint('merged_segments', len(merged))\nPY`
3. Inspect and validate final ordering and non-overlap (each contiguous cut reported once):
   - `python3 -c "import json; s=json.load(open('segments_merged.json'))['segments']; print('segments',len(s)); print('nonoverlap', all(s[i]['end']<=s[i+1]['start'] for i in range(len(s)-1)))"`

## Expected Result
A merged segments file (`segments_merged.json`) with chronologically ordered, non-overlapping intervals and correct `duration=end-start`.
