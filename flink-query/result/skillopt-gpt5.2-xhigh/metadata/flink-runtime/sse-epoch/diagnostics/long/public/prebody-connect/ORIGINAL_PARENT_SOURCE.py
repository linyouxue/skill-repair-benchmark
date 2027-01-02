"""Opt-in parent writer adapter for the separately reviewed prebody child.

No native/config/network changes at import. Copy source and a PUBLIC projection
only; original native config is written only by the unchanged original writer.
"""
from __future__ import annotations

from functools import wraps
import hashlib
import json
import os
from pathlib import Path
from urllib.parse import urlsplit

CHILD_NAME = '_skillopt_gpt52_prebody_child.py'
PARENT_NAME = '_skillopt_prebody_parent_runtime.py'
BOOTSTRAP_NAME = '_skillopt_prebody_bootstrap.py'
ALIASES = {'benchflow-ai360-gpt-5.2', 'openai/benchflow-ai360-gpt-5.2',
           'gpt-5.2', 'openai/gpt-5.2', 'benchflow-ai360-gpt-5.2-responses-bridge',
           'gpt-5.2-responses-bridge'}


class InjectionError(RuntimeError):
    pass


def encoded(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(',', ':')).encode()


def sha(data):
    return hashlib.sha256(data).hexdigest()


def write_new(path, data):
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL | getattr(os, 'O_NOFOLLOW', 0), 0o600)
    with os.fdopen(fd, 'wb') as handle:
        handle.write(data)


def public_config_projection(config):
    entries = config.get('model_list', [])
    if len(entries) != 6 or {e.get('model_name') for e in entries} != ALIASES:
        raise InjectionError('dedicated_six_GPT_aliases_required')
    if type(config.get('router_settings', {}).get('num_retries')) is not int or config['router_settings']['num_retries'] != 0:
        raise InjectionError('native_router_retry_zero_required')
    projection = []
    for e in entries:
        p = e['litellm_params']; url = urlsplit(p.get('api_base', ''))
        expected = 'openai/chat_completions/gpt-5.2' if e['model_name'].endswith('-responses-bridge') else 'openai/gpt-5.2'
        if (p.get('model') != expected or p.get('timeout') != 3600 or url.scheme != 'https'
                or url.hostname != 'maas.tatucloud.com' or url.port not in (None, 443)
                or url.path not in ('/deployer/AZUREOPENAI-default/v1', '/deployer/AZUREOPENAI-default/v1/') or url.username or url.password or url.query or url.fragment):
            raise InjectionError('public_endpoint_or_model_scope_unreviewed')
        projection.append({'model_name': e['model_name'], 'litellm_params': {
            'model': p['model'], 'timeout': p['timeout'], 'api_base': p['api_base']}})
    return {'model_list': projection, 'router_settings': {'num_retries': 0}}


class PrebodyInjectionRuntime:
    def __init__(self, directory, *, child_source, child_sha256, proxy_url):
        directory = Path(directory)
        if not directory.is_dir() or directory.is_symlink():
            raise InjectionError('existing_owned_evidence_parent_required')
        proxy = urlsplit(proxy_url)
        if (proxy.scheme != 'http' or proxy.hostname != '127.0.0.1' or not proxy.port
                or proxy.path not in ('', '/') or proxy.username or proxy.password or proxy.query or proxy.fragment):
            raise InjectionError('loopback_proxy_required')
        self.child = Path(child_source).read_bytes()
        if sha(self.child) != child_sha256:
            raise InjectionError('child_source_hash_changed')
        compile(self.child, CHILD_NAME, 'exec')
        self.parent = Path(__file__).read_bytes()
        self.child_sha256 = child_sha256; self.parent_sha256 = sha(self.parent)
        self.proxy_url = proxy_url
        self.evidence = directory / 'prebody-connect'
        self.evidence.mkdir(mode=0o700, exist_ok=False)
        write_new(self.evidence / 'ORIGINAL_CHILD_SOURCE.py', self.child)
        write_new(self.evidence / 'ORIGINAL_PARENT_SOURCE.py', self.parent)
        write_new(self.evidence / 'EVIDENCE_INDEX.json', encoded({
            'schema': 'gpt52-prebody-injection-evidence-index-v1',
            'child_source_sha256': self.child_sha256, 'parent_source_sha256': self.parent_sha256,
            'source_files': ['ORIGINAL_CHILD_SOURCE.py', 'ORIGINAL_PARENT_SOURCE.py'],
            'expected_runtime_evidence': ['EXPECTED_INSTALLATION.json', 'BOOTSTRAP_SOURCE.py',
                                          'CHILD_INSTALLED.json', 'CONNECTION_ATTEMPTS.jsonl'],
            'failure_alternative': 'CHILD_INSTALLATION_FAILED.json',
            'prepared_only_not_actual_installation': True, 'full_config_or_credentials_included': False}))
        self.module = self.original = self.wrapper = None
        self.writer_calls = 0; self.expected = None; self.cleanup_errors = []

    def bootstrap(self, expected):
        # No full config literal, key, secret reference or header is embedded.
        # The child reads its already-native private config and projects only
        # the same whitelist, then discards that full config object.
        return ('''from pathlib import Path
import hashlib, json, os, time
import yaml
from _skillopt_prebody_parent_runtime import public_config_projection, encoded, write_new
from _skillopt_gpt52_prebody_child import PrebodyConnectRecovery
_expected = json.loads(''' + repr(json.dumps(expected)) + ''')
_root = Path(__file__).parent
_out = Path(''' + repr(str(self.evidence)) + ''')
_owner = None
try:
    _child_sha = hashlib.sha256((_root / ''' + repr(CHILD_NAME) + ''').read_bytes()).hexdigest()
    _parent_sha = hashlib.sha256((_root / ''' + repr(PARENT_NAME) + ''').read_bytes()).hexdigest()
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
''').encode()

    def install(self, module):
        if self.module is not None or getattr(module, '_skillopt_log_retention_owner', None) is None:
            raise InjectionError('reviewed_log_retention_must_be_installed_first')
        original = module._write_runtime_files
        if getattr(original, '_skillopt_prebody_injection_runtime', False):
            raise InjectionError('injection_already_installed')
        owner = self

        @wraps(original)
        def writer(runtime_dir, *, config):
            entries = config.get('model_list', [])
            target = any(e.get('model_name') in ALIASES or e.get('litellm_params', {}).get('model')
                         in ('openai/gpt-5.2', 'openai/chat_completions/gpt-5.2') for e in entries)
            if not target:
                return original(runtime_dir, config=config)
            if owner.writer_calls != 0:
                raise InjectionError('one_dedicated_runtime_per_injector')
            owner.writer_calls += 1
            runtime_dir = Path(runtime_dir)
            try:
                projection = public_config_projection(config)
                owner.expected = {'child_source_sha256': owner.child_sha256,
                    'parent_source_sha256': owner.parent_sha256, 'proxy_url': owner.proxy_url,
                    'public_config_projection_sha256': sha(encoded(projection))}
                code = owner.bootstrap(owner.expected)
                owner.bootstrap_sha256 = sha(code)
                compile(code, BOOTSTRAP_NAME, 'exec')
                write_new(owner.evidence / 'EXPECTED_INSTALLATION.json', encoded(owner.expected))
                write_new(owner.evidence / 'BOOTSTRAP_SOURCE.py', code)
                result = original(runtime_dir, config=config)
                for name, data in ((CHILD_NAME, owner.child), (PARENT_NAME, owner.parent), (BOOTSTRAP_NAME, code)):
                    write_new(runtime_dir / name, data)
                site = runtime_dir / 'sitecustomize.py'
                if site.is_symlink() or not site.is_file():
                    raise InjectionError('native_sitecustomize_missing_or_symlink')
                with site.open('a') as handle:
                    handle.write('\ntry:\n    import _skillopt_prebody_bootstrap\nexcept BaseException:\n    raise SystemExit(86) from None\n')
                return result
            except BaseException as primary:
                try:
                    if runtime_dir.exists():
                        module.shutil.rmtree(runtime_dir)
                except BaseException as cleanup:
                    owner.cleanup_errors.append(type(cleanup).__name__)
                    primary.add_note('Prebody injection cleanup failed: ' + type(cleanup).__name__)
                raise

        writer._skillopt_prebody_injection_runtime = True
        module._write_runtime_files = writer
        self.module, self.original, self.wrapper = module, original, writer
        return self

    def uninstall(self):
        if self.module is not None:
            if self.module._write_runtime_files is not self.wrapper:
                raise InjectionError('writer_owner_changed')
            self.module._write_runtime_files = self.original
            self.module = None

    def verify_installation(self, *, proxy_pid):
        if self.evidence.is_symlink() or self.evidence.stat().st_mode & 0o077 or self.evidence.stat().st_uid != os.getuid():
            raise InjectionError('evidence_directory_identity_or_permissions')
        record = json.loads((self.evidence / 'CHILD_INSTALLED.json').read_text())
        if (type(proxy_pid) is not int or proxy_pid <= 1 or record.get('pid') != proxy_pid
                or record.get('installed') is not True or self.writer_calls != 1
                or record.get('child_source_sha256') != self.child_sha256
                or record.get('parent_source_sha256') != self.parent_sha256
                or record.get('bootstrap_source_sha256') != self.bootstrap_sha256
                or record.get('actual_config_projection_sha256') != self.expected['public_config_projection_sha256']
                or record.get('proxy_url') != self.proxy_url):
            raise InjectionError('actual_child_installation_identity_mismatch')
        for name in ('CHILD_INSTALLED.json', 'EXPECTED_INSTALLATION.json', 'BOOTSTRAP_SOURCE.py',
                     'ORIGINAL_CHILD_SOURCE.py', 'ORIGINAL_PARENT_SOURCE.py', 'CONNECTION_ATTEMPTS.jsonl'):
            p = self.evidence / name
            if p.is_symlink() or not p.is_file() or p.stat().st_mode & 0o077:
                raise InjectionError('evidence_file_missing_or_permissions')
        if sha((self.evidence / 'ORIGINAL_CHILD_SOURCE.py').read_bytes()) != self.child_sha256:
            raise InjectionError('child_source_evidence_changed')
        if (sha((self.evidence / 'ORIGINAL_PARENT_SOURCE.py').read_bytes()) != self.parent_sha256
                or sha((self.evidence / 'BOOTSTRAP_SOURCE.py').read_bytes()) != self.bootstrap_sha256
                or json.loads((self.evidence / 'EXPECTED_INSTALLATION.json').read_text()) != self.expected):
            raise InjectionError('parent_or_bootstrap_evidence_changed')
        return {'installation_identity_verified': True, 'actual_proxy_pid': proxy_pid,
                'child_source_sha256': self.child_sha256, 'parent_source_sha256': self.parent_sha256,
                'actual_config_projection_sha256': record['actual_config_projection_sha256'],
                'model_or_formal_health_approved': False}
