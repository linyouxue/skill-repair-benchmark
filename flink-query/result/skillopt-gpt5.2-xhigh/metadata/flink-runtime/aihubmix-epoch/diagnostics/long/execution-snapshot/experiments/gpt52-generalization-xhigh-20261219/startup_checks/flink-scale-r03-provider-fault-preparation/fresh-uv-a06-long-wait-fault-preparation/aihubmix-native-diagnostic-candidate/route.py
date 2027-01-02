"""Opt-in process-local exact Tatu AIHUBMIX route; import has no side effects.

No key access, request mutation, SDK patch, backend fallback, network, or files.
Pure config/body validators are contracts for later explicitly reviewed adapters;
this module does not claim to install a child per-request selector guard.
"""
from urllib.parse import urlsplit

BASE_URL='https://maas.tatucloud.com/deployer/AIHUBMIX-default/v1'
ENDPOINT=BASE_URL+'/chat/completions'
BACKEND='AIHUBMIX-default'
ENV_KEYS=('AI360_BASE_URL','OPENAI_BASE_URL','OPENAI_API_BASE')
ALIASES={'benchflow-ai360-gpt-5.2','openai/benchflow-ai360-gpt-5.2','gpt-5.2','openai/gpt-5.2',
         'benchflow-ai360-gpt-5.2-responses-bridge','gpt-5.2-responses-bridge'}


class RouteScopeError(RuntimeError):pass


def exact_base(value):
    if not isinstance(value,str):return False
    parsed=urlsplit(value)
    return (value in (BASE_URL,BASE_URL+'/') and parsed.scheme=='https'
        and parsed.hostname=='maas.tatucloud.com' and parsed.port in (None,443)
        and not parsed.username and not parsed.password and not parsed.query and not parsed.fragment)


def apply_gpt52_aihubmix_route(*,approved=False,requested_model='ai360/gpt-5.2',env=None):
    if approved is not True:raise RouteScopeError('explicit_process_local_approval_required')
    if requested_model!='ai360/gpt-5.2':
        if isinstance(requested_model,str) and requested_model.startswith(('ai360/gpt-5.2@','gpt-5.2@')):
            raise RouteScopeError('higher_precedence_model_selector_forbidden')
        return {'applied':False,'reason':'non_GPT52_route_unchanged'}
    if env is None:
        import os
        env=os.environ
    # Apply only after the existing base setup, and before any native runtime.
    # Refuse an explicit override that the native resolver would prioritize.
    explicit=env.get('BENCHFLOW_PROVIDER_BASE_URL','').strip()
    if explicit and not exact_base(explicit):raise RouteScopeError('explicit_endpoint_override_conflict')
    for name in ENV_KEYS:
        value=env.get(name)
        if value not in ('https://maas.tatucloud.com/v1','https://maas.tatucloud.com/v1/',BASE_URL,BASE_URL+'/'):
            raise RouteScopeError('expected_existing_Tatu_base_setup_missing_or_conflicting')
    for name,allowed in (('AI360_MODEL',{'gpt-5.2'}),('TATU_MODEL',{'gpt-5.2'}),
            ('SKILLOPT_MODEL',{'gpt-5.2'}),('BENCHMARK_MODEL',{'ai360/gpt-5.2'}),
            ('BENCHFLOW_PROVIDER_MODEL',ALIASES)):
        if env.get(name) and env[name] not in allowed:raise RouteScopeError('model_or_selector_override_conflict')
    # Validate every input before making these three endpoint-only mutations.
    for name in ENV_KEYS:env[name]=BASE_URL
    return {'applied':True,'requested_model':'ai360/gpt-5.2','upstream_model':'gpt-5.2',
        'requested_backend':BACKEND,'base_url':BASE_URL,'expected_upstream_endpoint':ENDPOINT,
        'changed_environment_keys':list(ENV_KEYS),'keys_models_payload_headers_budgets_retries_changed':False,
        'installed_child_per_request_guard':False,'actual_backend_served_or_stability_proven':False,
        'formal_execution_approved':False}


def validate_aihubmix_request_body(body):
    """Pure validator; caller must separately install/use it before a real send."""
    if not isinstance(body,dict) or body.get('model')!='gpt-5.2':
        raise RouteScopeError('exact_plain_gpt52_model_required')
    if 'deployer' in body or (isinstance(body.get('extra_body'),dict) and 'deployer' in body['extra_body']):
        raise RouteScopeError('simultaneous_body_selector_forbidden')
    return body


def validate_aihubmix_native_config(config):
    entries=config.get('model_list',[])
    if len(entries)!=6 or {e.get('model_name') for e in entries}!=ALIASES:
        raise RouteScopeError('canonical_six_aliases_required')
    if type(config.get('router_settings',{}).get('num_retries')) is not int or config['router_settings']['num_retries']!=0:
        raise RouteScopeError('native_retry_zero_required')
    for entry in entries:
        params=entry['litellm_params']
        expected='openai/chat_completions/gpt-5.2' if entry['model_name'].endswith('-responses-bridge') else 'openai/gpt-5.2'
        if params.get('model')!=expected or params.get('timeout')!=3600 or not exact_base(params.get('api_base')):
            raise RouteScopeError('exact_AIHUBMIX_route_model_timeout_required')
        if 'deployer' in params or (isinstance(params.get('extra_body'),dict) and 'deployer' in params['extra_body']):
            raise RouteScopeError('simultaneous_config_body_selector_forbidden')
    return config
