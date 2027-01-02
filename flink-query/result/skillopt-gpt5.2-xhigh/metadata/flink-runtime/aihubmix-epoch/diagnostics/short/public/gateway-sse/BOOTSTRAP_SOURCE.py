from pathlib import Path
import hashlib, json, os
import yaml
from _skillopt_prebody_parent_runtime import public_config_projection, encoded, write_new
_expected = json.loads('{"child_source_sha256": "3cc0f2f2007fcdd8d7f2ab977c7b153fc61b48254f06fea17453e7b6c701efe1", "parent_source_sha256": "f7b147f2643f0d7565336169a54277bafbb5cad098ebdfb729641feef0fedb49", "public_config_projection_sha256": "95cebcb49ca5a6c1c4758b6c1047202742e4a72d2432f597cbb919a703c508f7", "proxy_url": "http://127.0.0.1:64459"}')
_root = Path(__file__).parent
_public = Path('<WORKSPACE>/experiments/gpt52-generalization-xhigh-20261219/provider_probes/native-aihubmix-sse-short-8c0a392b0d43/gateway-sse')
_spool = Path('<WORKSPACE>/.local/gpt52-sse-vault/gpt52-generalization-xhigh-20261219/native-aihubmix-sse-short-8c0a392b0d43')
_class = _original = _wrapped = None
try:
    for _name, _digest in {'_skillopt_gpt52_sse_child.py': '3cc0f2f2007fcdd8d7f2ab977c7b153fc61b48254f06fea17453e7b6c701efe1', '_skillopt_gpt52_sse_parent.py': 'f7b147f2643f0d7565336169a54277bafbb5cad098ebdfb729641feef0fedb49'}.items():
        if hashlib.sha256((_root / _name).read_bytes()).hexdigest() != _digest:
            raise RuntimeError('sse_copied_source_changed')
    _before = json.loads((Path('<WORKSPACE>/experiments/gpt52-generalization-xhigh-20261219/provider_probes/native-aihubmix-sse-short-8c0a392b0d43/prebody-connect') / 'CHILD_INSTALLED.json').read_text())
    if (_before.get('pid') != os.getpid() or _before.get('installed') is not True
        or _before.get('child_source_sha256') != '9814765bef6bc092be9f9621acf322831257eecfb7529ba7f9532bc665ba2746'
        or _before.get('parent_source_sha256') != '4c39ff5a2333a3f05455f7c3b5e763366522b135b774997fad533d9a3b5bf9e8'):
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
