from pathlib import Path
import hashlib, json, os
import yaml
from _skillopt_prebody_parent_runtime import public_config_projection, encoded, write_new
_expected = json.loads('{"child_source_sha256": "e7c5dd9200f5d688212a9fe00e0a2a5dcf2586a5cd14832710b34f8b75e8f980", "parent_source_sha256": "c0e5973cabecf3a8c39c814128f8448b9652bbc00a47ae707f6032ed5d8efe06", "public_config_projection_sha256": "b238a5322122e7e62f00ab9270dd32616759b7e1c5c6319c0770274649596934", "proxy_url": "http://127.0.0.1:64459"}')
_root = Path(__file__).parent
_public = Path('<WORKSPACE>/experiments/gpt52-generalization-xhigh-20261219/provider_probes/native-azure-sse-short-bac58b9b69b5/gateway-sse')
_spool = Path('<WORKSPACE>/.local/gpt52-sse-vault/gpt52-generalization-xhigh-20261219/native-azure-sse-short-bac58b9b69b5')
_class = _original = _wrapped = None
try:
    for _name, _digest in {'_skillopt_gpt52_sse_child.py': 'e7c5dd9200f5d688212a9fe00e0a2a5dcf2586a5cd14832710b34f8b75e8f980', '_skillopt_gpt52_sse_parent.py': 'c0e5973cabecf3a8c39c814128f8448b9652bbc00a47ae707f6032ed5d8efe06'}.items():
        if hashlib.sha256((_root / _name).read_bytes()).hexdigest() != _digest:
            raise RuntimeError('sse_copied_source_changed')
    _before = json.loads((Path('<WORKSPACE>/experiments/gpt52-generalization-xhigh-20261219/provider_probes/native-azure-sse-short-bac58b9b69b5/prebody-connect') / 'CHILD_INSTALLED.json').read_text())
    if (_before.get('pid') != os.getpid() or _before.get('installed') is not True
        or _before.get('child_source_sha256') != '2fa7c9069427a090982344c67e959c0156aaf6746bf15a8eed786e4f4bfcd838'
        or _before.get('parent_source_sha256') != 'c840501202c333b29211bc1c73e86e0edc51fe5776c6f03a00dbc02bbdb25c89'):
        raise RuntimeError('prebody_child_pid_or_source_changed')
    _config = yaml.safe_load((_root / 'config.yaml').read_bytes())
    _projection = public_config_projection(_config)
    del _config
    _projection_sha = hashlib.sha256(encoded(_projection)).hexdigest()
    if _projection_sha != _expected['public_config_projection_sha256']:
        raise RuntimeError('sse_public_projection_changed')
    from _skillopt_gpt52_sse_child import make_wrapper
    from litellm.llms.openai.openai import OpenAIChatCompletion
    _class = OpenAIChatCompletion
    _original = _class.make_openai_chat_completion_request
    if getattr(_original, '_skillopt_sse_injection_owner', None) is not None:
        raise RuntimeError('sse_method_already_owned')
    _wrapped = make_wrapper(_original, evidence_root=_spool,
        expected_proxy_url=_expected['proxy_url'], enabled=True)
    _wrapped._skillopt_sse_injection_owner = _expected['child_source_sha256']
    _class.make_openai_chat_completion_request = _wrapped
    write_new(_public / 'CHILD_INSTALLED.json', encoded({'pid': os.getpid(), 'installed': True,
        'child_source_sha256': _expected['child_source_sha256'],
        'parent_source_sha256': _expected['parent_source_sha256'],
        'bootstrap_source_sha256': hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
        'actual_config_projection_sha256': _projection_sha, 'prebody_pid': _before['pid'],
        'proxy_url': _expected['proxy_url'], 'raw_local_only': True}))
except BaseException as _error:
    if _class is not None and _wrapped is not None and _class.make_openai_chat_completion_request is _wrapped:
        _class.make_openai_chat_completion_request = _original
    try:
        write_new(_public / 'CHILD_INSTALLATION_FAILED.json', encoded({'pid': os.getpid(),
            'installed': False, 'error_class': type(_error).__name__}))
    except BaseException:
        pass
    raise SystemExit(86) from None
