from pathlib import Path
import hashlib, json, os, time
import yaml
from _skillopt_prebody_parent_runtime import public_config_projection, encoded, write_new
from _skillopt_gpt52_prebody_child import PrebodyConnectRecovery
_expected = json.loads('{"child_source_sha256": "6b73641864183bc5e6d00ae0233f1edb4dd905fc9a17c273c405aa5de13c7fc9", "parent_source_sha256": "3c1b7eed66a9c7a13061d605797989e22ca3f13ff3e3d575c5ad60f37c4f8405", "proxy_url": "http://127.0.0.1:64459", "public_config_projection_sha256": "dfcc3ffc6cf7de97c08f69cb39db93f42553435d95a2c4d56cca3efee221e458"}')
_root = Path(__file__).parent
_out = Path('<WORKSPACE>/experiments/gpt52-generalization-xhigh-20261219/provider_probes/native-long-3c8001769024/prebody-connect')
_owner = None
try:
    _child_sha = hashlib.sha256((_root / '_skillopt_gpt52_prebody_child.py').read_bytes()).hexdigest()
    _parent_sha = hashlib.sha256((_root / '_skillopt_prebody_parent_runtime.py').read_bytes()).hexdigest()
    _config = yaml.safe_load((_root / 'config.yaml').read_bytes())
    _projection = public_config_projection(_config)
    del _config
    _projection_sha = hashlib.sha256(encoded(_projection)).hexdigest()
    if (_child_sha != _expected['child_source_sha256'] or _parent_sha != _expected['parent_source_sha256']
            or _projection_sha != _expected['public_config_projection_sha256']):
        raise RuntimeError('child_source_or_public_config_projection_changed')
    _owner = PrebodyConnectRecovery(config=_projection, proxy_url=_expected['proxy_url'],
                                  journal=_out / 'CONNECTION_ATTEMPTS.jsonl', approved=True).install()
    write_new(_out / 'CHILD_INSTALLED.json', encoded({'pid': os.getpid(), 'unix_time': time.time(),
        'child_source_sha256': _child_sha, 'parent_source_sha256': _parent_sha,
        'bootstrap_source_sha256': hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
        'actual_config_projection_sha256': _projection_sha, 'proxy_url': _expected['proxy_url'],
        'installed': True, 'full_config_or_credentials_included': False}))
except BaseException as _error:
    try:
        if _owner is not None:
            _owner.uninstall()
    except BaseException:
        pass
    try:
        write_new(_out / 'CHILD_INSTALLATION_FAILED.json', encoded({'pid': os.getpid(),
            'error_class': type(_error).__name__, 'installed': False}))
    except BaseException:
        pass
    raise SystemExit(86) from None
