"""Pure JSON, finite-domain request guard. No imports of native code or I/O.

This does not install a hook or authorize a request. The caller must invoke the
checks before origin/send and independently bind each plane to one request.
Opaque reasoning and item IDs are compared literally; no decoding is provided.
"""
from copy import deepcopy
import hashlib
import json
import math

FRONT_ALIASES=frozenset({'benchflow-ai360-gpt-5.2-responses-bridge','gpt-5.2-responses-bridge'})
TOOLS_SHA='45cff1e7c6364a5512c9a3ae0878a90251c11abfef4b7178795fa8d148b43e09'
TOOL_NAMES=frozenset({'terminal','file_editor','task_tracker','finish','think','invoke_skill'})
FIELDS=frozenset({'model','input','instructions','tools','tool_choice','reasoning','temperature',
                  'store','stream','include','max_output_tokens','metadata',
                  'prompt_cache_key','prompt_cache_retention','reasoning_effort'})

class PlaneGuardError(ValueError):
    def __init__(self,code,paths=()):
        self.code=code;self.paths=tuple(paths)
        super().__init__(code+(' at '+','.join(self.paths) if self.paths else ''))

def _require(ok,code,path=None):
    if not ok:raise PlaneGuardError(code,()if path is None else (path,))

def _json_value(value,path=''):
    kind=type(value)
    if kind in (str,int,bool,type(None)):return
    if kind is float:
        _require(math.isfinite(value),'nonfinite_JSON_number',path);return
    if kind is list:
        for i,item in enumerate(value):_json_value(item,path+'/'+str(i))
        return
    if kind is dict:
        _require(all(type(k) is str for k in value),'nonstring_JSON_key',path)
        for k,item in value.items():_json_value(item,path+'/'+k)
        return
    raise PlaneGuardError('not_JSON_value',(path,))

def _diff(expected,actual,path=''):
    # JSON bools must not compare equal to0/1; preserve number representation too.
    if type(expected) is not type(actual):return [path or '/']
    if type(expected) is dict:
        out=[]
        for k in sorted(set(expected)|set(actual)):
            at=path+'/'+k
            if k not in expected or k not in actual:out.append(at)
            else:out.extend(_diff(expected[k],actual[k],at))
        return out
    if type(expected) is list:
        if len(expected)!=len(actual):return [path or '/']
        return [p for i,(a,b) in enumerate(zip(expected,actual))for p in _diff(a,b,path+'/'+str(i))]
    return []if expected==actual else [path or '/']

def _same(expected,actual,code):
    paths=_diff(expected,actual)
    if paths:raise PlaneGuardError(code,paths)

def _input_shape(items):
    _require(type(items) is list and bool(items),'input_list_required','/input')
    calls=set();outputs=set()
    def no_markers(v,path):
        if type(v) is dict:
            _require(not any(k in v for k in ('cache_control','namespace')),'unsupported_input_marker',path)
            for k,w in v.items():no_markers(w,path+'/'+k)
        elif type(v) is list:
            for i,w in enumerate(v):no_markers(w,path+'/'+str(i))
    no_markers(items,'/input')
    for i,item in enumerate(items):
        path='/input/'+str(i);_require(type(item) is dict,'input_item_object',path)
        if 'id'in item:_require(type(item['id']) is str and bool(item['id']),'item_ID_string',path)
        if 'status'in item:_require(item['status']in('in_progress','completed','incomplete'),'item_status',path)
        kind=item.get('type')
        if kind=='function_call':
            _require(set(item)<= {'type','id','call_id','name','arguments','status'},'unknown_function_call_field',path)
            _require(item.get('name') in TOOL_NAMES and type(item.get('arguments')) is str,'function_call_shape',path)
            cid=item.get('call_id');_require(type(cid) is str and bool(cid) and cid not in calls,'function_call_ID',path)
            calls.add(cid)
        elif kind=='function_call_output':
            _require(set(item)<= {'type','id','call_id','output','status'},'unknown_function_output_field',path)
            cid=item.get('call_id');_require(type(cid) is str and cid in calls,'function_output_ID',path)
            # The pinned TerminalObservation error path yields two TextContent
            # parts. The pinned Message serializer emits one adjacent output
            # per part with the same call_id; preserve both, never join/dedupe.
            _require(cid not in outputs or (i>0 and items[i-1].get('type')=='function_call_output'
                     and items[i-1].get('call_id')==cid),'noncontiguous_function_output_group',path)
            _require(type(item.get('output')) is str,'function_output_string',path);outputs.add(cid)
        elif kind=='reasoning':
            _require(set(item)<= {'type','id','status','summary','encrypted_content','content'},'unknown_reasoning_field',path)
            _require(type(item.get('summary')) is list,'opaque_reasoning_shape',path)
            if 'encrypted_content' in item:_require(type(item['encrypted_content']) is str,'opaque_reasoning_shape',path)
            if 'content' in item:
                _require(type(item['content']) is list,'reasoning_content_shape',path)
                for part in item['content']:
                    _require(type(part) is dict and set(part)=={'type','text'} and part['type']=='reasoning_text'
                             and type(part['text']) is str,'reasoning_content_shape',path)
            for part in item['summary']:
                _require(type(part) is dict and set(part)=={'type','text'} and part['type']=='summary_text'
                         and type(part['text']) is str,'reasoning_summary_shape',path)
        else:
            _require(kind in (None,'message') and set(item)<= {'type','id','role','content','status'},'unknown_message_shape',path)
            _require(item.get('role') in ('system','developer','user','assistant'),'message_role',path)
            content=item.get('content')
            _require(type(content)in(str,list),'message_content',path)
            if type(content) is list:
                for part in content:
                    _require(type(part) is dict and part.get('type')in('input_text','output_text')
                             and type(part.get('text')) is str and set(part)<= {'type','text','annotations','logprobs'},'unknown_text_part',path)
    _require(calls==outputs,'incomplete_function_history','/input')

def _supported(body,*,front):
    _require(type(body) is dict,'body_object');_json_value(body)
    _require(set(body)<=FIELDS,'unsupported_body_field')
    _require(body.get('model')in FRONT_ALIASES if front else body.get('model')=='gpt-5.2','wrong_model','/model')
    _require(type(body.get('temperature')) is float and body['temperature']==1.0,'wrong_temperature','/temperature')
    _same({'effort':'xhigh'},body.get('reasoning'),'wrong_effort')
    _require(body.get('store') is False and ('stream' not in body or body['stream'] is False),'literal_false_store_optional_nonstream')
    if 'reasoning_effort' in body:
        _require(front and body['reasoning_effort']=='xhigh','redundant_effort_must_match_xhigh','/reasoning_effort')
    _require(('prompt_cache_key' in body)==('prompt_cache_retention' in body),'cache_pair_required')
    if 'prompt_cache_key' in body:
        _require(type(body['prompt_cache_key']) is str,'cache_key_string','/prompt_cache_key')
        _require(type(body['prompt_cache_retention']) is str and body['prompt_cache_retention']=='24h','cache_retention_24h','/prompt_cache_retention')
    _require(body.get('tool_choice')=='auto','unsupported_tool_choice','/tool_choice')
    _require('instructions'not in body or type(body['instructions']) is str,'instructions_string','/instructions')
    if 'include'in body:
        value=body['include']
        _require((front and value is None)or value==[]or value==['reasoning.encrypted_content'],'unsupported_include','/include')
    if 'max_output_tokens'in body:
        _require(front and body['max_output_tokens'] is None,'numeric_or_normalized_cap_forbidden','/max_output_tokens')
    if 'metadata'in body:_require(type(body['metadata']) is dict,'metadata_object','/metadata')
    tools=body.get('tools')
    _require(type(tools) is list and len(tools)==6,'six_tools_required','/tools')
    actual=hashlib.sha256(json.dumps(tools,sort_keys=True,separators=(',',':'),ensure_ascii=True).encode()).hexdigest()
    _require(actual==TOOLS_SHA,'tools_schema_mismatch','/tools')
    _input_shape(body.get('input'))

def _original_projection(front,plane):
    _require(type(plane) is dict,'prehook_plane_object')
    result={}
    for key in front:
        _require(key in plane,'original_field_missing_before_or_after','/'+key)
        if key=='metadata':
            value=plane[key];_require(type(value) is dict,'original_metadata_missing','/metadata')
            result[key]={}
            for original_key in front[key]:
                _require(original_key in value,'original_metadata_key_missing','/metadata/'+original_key)
                result[key][original_key]=value[original_key]
        else:result[key]=plane[key]
    _json_value(result)
    return deepcopy(result)

def validate_front_to_normalized(front,before,after,normalized):
    """Check original frontend fields and return an independent expected body.

    Extra proxy/auth fields outside the original frontend key set are ignored
    only in the prehook planes. For metadata, original user keys are projected
    separately; collision/overwrite fails and internal additions never reach
    expected normalized JSON. Final normalized keys must match exactly.
    """
    _supported(front,front=True)
    _same(front,_original_projection(front,before),'before_prehook_original_mismatch')
    _same(front,_original_projection(front,after),'after_prehook_original_mismatch')
    expected=deepcopy(front);expected['model']='gpt-5.2';nullable=[]
    consumed=[]
    if 'reasoning_effort' in expected:
        expected.pop('reasoning_effort');consumed.append('reasoning_effort')
    for field in ('include','max_output_tokens'):
        if field in expected and expected[field] is None:
            expected.pop(field);nullable.append(field)
    _supported(expected,front=False)
    _require(type(normalized) is dict,'normalized_object');_json_value(normalized)
    _same(expected,normalized,'normalized_mismatch')
    return {'passed':True,'expected_normalized':expected,'nullable_unspecified':nullable,
            'opaque_or_item_ID_decoding_performed':False,
            'original_metadata_present':'metadata'in front,
            'original_metadata':deepcopy(front.get('metadata')),
            'native_consumed_redundant_fields':consumed,
            'normalized_stream_field_present':'stream' in expected,
            'nonstream_semantics':'explicit_false' if 'stream' in expected else 'native_absent_default',
            'cache_fields_preserved':all(expected.get(k)==front.get(k) for k in ('prompt_cache_key','prompt_cache_retention'))}

def validate_prepared(expected,wire):
    """Expected is validated nonstream normalized JSON, wire is parsed JSON.

    Exact stream:false or native-absent-default -> true is the only prepared-body change. This checks JSON
    values and field presence, not HTTP bytes/header/auth or remote receipt.
    """
    _supported(expected,front=False)
    _require(type(wire) is dict,'prepared_object');_json_value(wire)
    prepared=deepcopy(expected);prepared['stream']=True
    _same(prepared,wire,'prepared_mismatch')
    return {'passed':True,'only_prepared_change':'/stream:false->true' if 'stream' in expected else '/stream:absent(native-nonstream-default)->true'}
