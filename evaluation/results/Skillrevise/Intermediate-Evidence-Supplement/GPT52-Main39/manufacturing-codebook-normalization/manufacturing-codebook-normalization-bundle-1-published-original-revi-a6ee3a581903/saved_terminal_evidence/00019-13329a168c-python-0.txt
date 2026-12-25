import json, math, re
from difflib import SequenceMatcher
import pandas as pd

OUTPUT_PATH = '/app/output/solution.json'
THRESHOLD = 0.22

# ----------------- helpers -----------------

def norm_station(s):
    return str(s).strip().upper()

def norm_text(s):
    if s is None or (isinstance(s, float) and math.isnan(s)):
        return ''
    s = str(s)
    trans = str.maketrans({
        '，': ',',
        '。': '.',
        '；': ';',
        '：': ':',
        '／': '/',
        '＋': '+',
        '（': '(',
        '）': ')',
    })
    s = s.translate(trans)
    s = re.sub(r'\s+', ' ', s).strip()
    return s

TOK_RE = re.compile(r"[A-Za-z0-9_]+|[\u4e00-\u9fff]+")

def tokenize(s):
    return TOK_RE.findall(norm_text(s).lower())

# Split segments on strong separators; newlines handled separately
SEG_SPLIT_RE = re.compile(r"(?:\s*[\\/／]\s*|[;；]+|[。\.]+)")
PLUS_SPLIT_RE = re.compile(r"\s*[+＋&＆]\s*")

def split_segments(raw_reason_text, max_segments=5):
    raw = '' if raw_reason_text is None else str(raw_reason_text)
    if not raw.strip():
        return ['']

    # normalize newlines to ';' without using escape sequences in source
    raw = raw.replace(chr(10), ';')

    parts = [p for p in SEG_SPLIT_RE.split(raw) if p != '']
    segs = []
    for p in parts:
        if ('+' in p) or ('＋' in p) or ('&' in p) or ('＆' in p):
            subs = [x for x in PLUS_SPLIT_RE.split(p) if x != '']
        else:
            subs = [p]
        segs.extend(subs)

    if not segs:
        segs = [raw]
    if len(segs) > max_segments:
        segs = segs[:max_segments]
    return segs

def choose_span_text(raw, seg):
    raw_s = '' if raw is None else str(raw)
    seg_s = '' if seg is None else str(seg)
    stripped = seg_s.strip()
    if stripped and stripped in raw_s:
        return stripped
    return seg_s

# ----------------- codebooks -----------------

def load_codebook(path):
    df = pd.read_csv(path)
    entries = []
    for _, r in df.iterrows():
        scopes = set(norm_station(x) for x in str(r.get('station_scope', '')).split(';') if str(x).strip())
        keywords = [k.strip().lower() for k in str(r.get('keywords_examples', '')).split(',') if k.strip()]
        entry_text = f"{r.get('standard_label','')} {r.get('keywords_examples','')} {r.get('category_lv1','')} {r.get('category_lv2','')} {r.get('code','')}"
        entries.append({
            'code': str(r['code']),
            'label': str(r['standard_label']),
            'scopes': scopes,
            'keywords': keywords,
            'entry_norm': norm_text(entry_text).lower(),
            'tok_set': set(tokenize(entry_text)),
        })
    return entries

codebooks = {
    'P1_POWER': load_codebook('/app/data/codebook_P1_POWER.csv'),
    'P2_CTRL': load_codebook('/app/data/codebook_P2_CTRL.csv'),
    'P3_RF': load_codebook('/app/data/codebook_P3_RF.csv'),
}

# ----------------- scoring / prediction -----------------

def score_entry(seg_norm, seg_tok_set, entry):
    hits = 0
    for k in entry['keywords'][:10]:
        if k and k in seg_norm:
            hits += 1

    denom = min(5, max(1, len(entry['keywords'])))
    kw_score = min(1.0, hits / denom)

    inter = len(seg_tok_set & entry['tok_set'])
    union = len(seg_tok_set | entry['tok_set']) or 1
    jac = inter / union

    sr = SequenceMatcher(None, seg_norm, entry['entry_norm']).ratio()

    score = 0.55 * kw_score + 0.30 * jac + 0.15 * sr
    if hits > 0 and inter > 0:
        score = min(1.0, score + 0.05)
    return float(score)

def calibrate_confidence(best_score, margin, is_unknown):
    if is_unknown:
        conf = 0.05 + 0.44 * (best_score / THRESHOLD if THRESHOLD else 0.0)
        return float(min(0.49, max(0.01, conf)))

    base = (best_score - THRESHOLD) / (1.0 - THRESHOLD)
    conf = 0.55 + 0.44 * max(0.0, min(1.0, base))

    if margin < 0.02:
        conf *= 0.75
    elif margin < 0.05:
        conf *= 0.85
    elif margin < 0.10:
        conf *= 0.93

    return float(min(0.99, max(0.52, conf)))

def predict_segment(rec, span_text):
    product = rec['product_id']
    station = norm_station(rec['station'])
    entries = [e for e in codebooks.get(product, []) if (not e['scopes'] or station in e['scopes'])]

    seg_norm = norm_text(span_text).lower()
    seg_norm = (seg_norm + ' ' + norm_text(rec.get('test_item', '')).lower() + ' ' + norm_text(rec.get('fail_code', '')).lower()).strip()
    seg_tok_set = set(tokenize(seg_norm))

    best = None
    second = None

    for e in entries:
        s = score_entry(seg_norm, seg_tok_set, e)
        item = (s, e['code'], e)
        if best is None or item[0] > best[0] or (item[0] == best[0] and item[1] < best[1]):
            second = best
            best = item
        elif second is None or item[0] > second[0] or (item[0] == second[0] and item[1] < second[1]):
            second = item

    best_score = float(best[0]) if best else 0.0
    second_score = float(second[0]) if second else 0.0
    margin = max(0.0, best_score - second_score)

    if (best is None) or (best_score < THRESHOLD):
        conf = calibrate_confidence(best_score, margin, is_unknown=True)
        return {
            'pred_code': 'UNKNOWN',
            'pred_label': '',
            'confidence': round(conf, 3),
            'rationale': f"Low textual evidence (score={best_score:.3f} < {THRESHOLD}); station={station} enforced.",
        }

    e = best[2]
    hit_kw = [k for k in e['keywords'] if k and k in seg_norm][:2]
    kw_txt = ', '.join(hit_kw) if hit_kw else 'token overlap'
    conf = calibrate_confidence(best_score, margin, is_unknown=False)
    return {
        'pred_code': e['code'],
        'pred_label': e['label'],
        'confidence': round(conf, 3),
        'rationale': f"Matched {kw_txt}; station={station} in station_scope; score={best_score:.3f}, margin={margin:.3f}.",
    }

# ----------------- run -----------------
logs = pd.read_csv('/app/data/test_center_logs.csv')

records_out = []
for _, r in logs.iterrows():
    raw_reason = '' if r.get('raw_reason_text') is None else str(r.get('raw_reason_text'))
    segs = split_segments(raw_reason)

    normalized = []
    for i, seg in enumerate(segs, start=1):
        span_text = choose_span_text(raw_reason, seg)
        pred = predict_segment(r, span_text)
        normalized.append({
            'segment_id': f"{r['record_id']}-S{i}",
            'span_text': span_text,
            'pred_code': pred['pred_code'],
            'pred_label': pred['pred_label'],
            'confidence': pred['confidence'],
            'rationale': pred['rationale'],
        })

    records_out.append({
        'record_id': str(r['record_id']),
        'product_id': str(r['product_id']),
        'station': str(r['station']),
        'engineer_id': str(r['engineer_id']),
        'raw_reason_text': raw_reason,
        'normalized': normalized,
    })

solution = {'records': records_out}

with open(OUTPUT_PATH, 'w', encoding='utf-8') as f:
    json.dump(solution, f, ensure_ascii=False, separators=(',', ':'))

# ----------------- verify -----------------
with open(OUTPUT_PATH, 'r', encoding='utf-8') as f:
    loaded = json.load(f)

assert isinstance(loaded, dict) and 'records' in loaded
assert len(loaded['records']) == len(records_out)
rec0 = loaded['records'][0]
for k in ['record_id', 'product_id', 'station', 'engineer_id', 'raw_reason_text', 'normalized']:
    assert k in rec0
n0 = rec0['normalized'][0]
for k in ['segment_id', 'span_text', 'pred_code', 'pred_label', 'confidence', 'rationale']:
    assert k in n0

print('WROTE', OUTPUT_PATH, 'records', len(loaded['records']))
