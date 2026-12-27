"""Bounded, training-only evidence for set3, with recorded deduplication policy."""
import hashlib
import json
from pathlib import Path

CHUNK = 100_000
COMMON_LIMIT = 24_000


def compact_json(value):
    return json.dumps(value, ensure_ascii=False, separators=(',', ':'))


def summarize(value, depth=0):
    # Preserve scalar verifier totals and representative items without repeating
    # thousands of individual prices or tests in every optimizer request.
    if isinstance(value, dict):
        if depth >= 4:
            return {'keys': list(value)[:12], 'key_count': len(value)}
        return {k: summarize(v, depth+1) for k,v in list(value.items())[:20]}
    if isinstance(value, list):
        if len(value) > 5:
            return {'count': len(value), 'first': [summarize(v,depth+1) for v in value[:3]],
                    'last': [summarize(v,depth+1) for v in value[-2:]]}
        return [summarize(v,depth+1) for v in value] if depth < 4 else {'count':len(value)}
    return value[:500] if isinstance(value,str) else value


def material(package):
    package = Path(package).resolve()
    diagnosis = package/'diagnosis'
    index = json.loads((diagnosis/'index.json').read_text(encoding='utf-8'))
    records = index['records']
    references = list(records.values()) if isinstance(records,dict) else [r['path'] for r in records]
    common, evidence, counts = [], [], {}
    for name in references:
        path=(diagnosis/name).resolve()
        if not path.is_relative_to(diagnosis.resolve()):
            raise ValueError('Training record escapes diagnosis directory')
        text=path.read_text(encoding='utf-8')
        if path.name == 'llm_trajectory.jsonl':
            # Each call repeats the whole accumulated message history. Include each
            # exact message once, reference repeats by digest, and retain responses.
            seen=set(); calls=[]
            for line in text.splitlines():
                row=json.loads(line)
                req=row.get('request',{}) or {}; res=row.get('response',{}) or {}
                body=req.get('body',{}) or {}
                messages=body.get('messages',[]) if isinstance(body,dict) else []
                compact_messages=[]
                for message in messages:
                    digest=hashlib.sha256(compact_json(message).encode()).hexdigest()
                    if digest in seen:
                        compact_messages.append({'repeated_message_sha256':digest})
                    else:
                        seen.add(digest)
                        compact_messages.append({'message_sha256':digest,'message':message})
                response=res.get('body')
                if isinstance(response,dict):
                    response={k:v for k,v in response.items() if k in
                              ('choices','output','error','status','incomplete_details','usage','model','reasoning')}
                calls.append(compact_json({'timestamp':req.get('timestamp'),'model':body.get('model') if isinstance(body,dict) else None,
                    'messages':compact_messages,'response_status':res.get('status_code'),'response':response}))
            text='\n'.join(calls)
            counts['unique_llm_request_messages']=len(seen); counts['llm_calls']=len(calls)
        evidence.append('TRAINING_SOURCE_FILE '+path.relative_to(package).as_posix()+'\n'+text)
    for path in sorted((diagnosis/'outputs').glob('*.json')):
        if path.parent != diagnosis/'outputs':
            continue
        text=path.read_text(encoding='utf-8')
        common.append(path.name+'\n'+compact_json(summarize(json.loads(text))))
        evidence.append('TRAINING_OUTPUT_FILE '+path.relative_to(package).as_posix()+'\n'+text)
    common_text='\n'.join(common)
    if len(common_text)>COMMON_LIMIT:
        common_text=common_text[:COMMON_LIMIT]+'\n[Summary truncated; complete outputs appear in diagnosis windows.]'
    joined='\n'.join(evidence)
    windows=[joined[i:i+CHUNK] for i in range(0,len(joined),CHUNK)]
    if not windows:
        raise RuntimeError('No training evidence')
    counts.update(common_chars=len(common_text),window_chars=CHUNK,windows=len(windows),
                  evidence_chars=len(joined),training_only=True,
                  repeated_llm_messages='exact digest deduplication',
                  full_raw_records_retained_on_disk=True,full_json_outputs_in_windows=True)
    return common_text,windows,counts
