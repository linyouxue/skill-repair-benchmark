"""Explicit long-diagnostic-only one-shot SDK budget observer; import never patches."""
from functools import wraps
import hashlib
import json
import os
from pathlib import Path
import time


def digest(raw): return hashlib.sha256(raw).hexdigest()


def write_new(path, value):
    raw = (json.dumps(value, indent=2) + '\n').encode()
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(fd, 'wb') as handle: handle.write(raw)


class ChildCapObserver:
    def __init__(self, evidence, expected_sha256):
        self.evidence = Path(evidence)
        if digest(Path(__file__).read_bytes()) != expected_sha256:
            raise RuntimeError('observer_source_mismatch')
        self.source_sha256 = expected_sha256
        self.calls = 0; self.original = self.wrapper = None

    def install(self):
        import openai
        if self.original is not None: raise RuntimeError('already_installed')
        original = openai.AsyncOpenAI._build_request
        owner = self
        @wraps(original)
        def build(client, *args, **kwargs):
            request = original(client, *args, **kwargs)
            if (request.method != 'POST' or request.url.scheme != 'https'
                or request.url.host != 'maas.tatucloud.com' or request.url.port not in (None, 443)
                or request.url.path != '/v1/chat/completions'):
                return request
            if owner.calls != 0: raise RuntimeError('second_model_build_forbidden')
            owner.calls += 1
            raw = request.content; body = json.loads(raw)
            caps = {k: body[k] for k in ('max_tokens', 'max_completion_tokens', 'max_output_tokens') if k in body}
            timeout = request.extensions.get('timeout')
            if not (body.get('model') == 'gpt-5.2' and body.get('reasoning_effort') == 'xhigh'
                    and body.get('stream', False) is False and len(caps) == 1
                    and all(type(v) is int and v == 32768 for v in caps.values())
                    and type(client.max_retries) is int and client.max_retries == 0
                    and isinstance(timeout, dict) and set(timeout) == {'connect', 'read', 'write', 'pool'}
                    and all(type(v) in (int, float) and v == 3600 for v in timeout.values())):
                raise RuntimeError('unexpected_single_long_request_budget')
            write_new(owner.evidence / 'SDK_REQUEST_BUDGET.json', {
                'pid': os.getpid(), 'source_sha256': owner.source_sha256,
                'observed_unix_time': time.time(), 'method': 'POST', 'model': body['model'],
                'reasoning_effort': body['reasoning_effort'], 'stream_field_present': 'stream' in body,
                'stream': body.get('stream', False), 'output_cap_fields': caps,
                'sdk_max_retries': client.max_retries, 'timeout': timeout,
                'body_sha256': digest(raw), 'body_bytes': len(raw),
                'stage': 'SDK-built-before-transport; not proof of successful transmission',
                'headers_key_or_prompt_recorded': False})
            return request
        build._skillopt_long_cap_observer = True
        if getattr(original, '_skillopt_long_cap_observer', False): raise RuntimeError('existing_long_observer')
        self.original, self.wrapper = original, build
        openai.AsyncOpenAI._build_request = build
        write_new(self.evidence / 'INSTALLED.json', {'pid': os.getpid(), 'source_sha256': self.source_sha256,
            'purpose': 'single-long-synthetic-diagnostic', 'maximum_model_builds': 1})
        return self

    def uninstall(self):
        import openai
        if self.original is not None:
            if openai.AsyncOpenAI._build_request is not self.wrapper: raise RuntimeError('SDK_owner_changed')
            openai.AsyncOpenAI._build_request = self.original
            self.original = None


class LongCapRuntime:
    def __init__(self, out):
        self.source = Path(__file__).read_bytes(); self.source_sha256 = digest(self.source)
        self.evidence = Path(out) / 'single-long-budget'; self.evidence.mkdir(mode=0o700, exist_ok=False)
        fd = os.open(self.evidence / 'OBSERVER_SOURCE.py', os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        with os.fdopen(fd, 'wb') as handle: handle.write(self.source)
        self.module = self.original = self.wrapper = None; self.writer_calls = 0

    def install(self, module):
        from scripts.gpt52_prebody_injection_runtime_candidate import public_config_projection
        original = module._write_runtime_files
        if (self.module is not None or not getattr(original, '_skillopt_prebody_injection_runtime', False)
                or getattr(original, '_skillopt_long_cap_runtime', False)):
            raise RuntimeError('Recovery_must_be_installed_first')
        owner = self
        @wraps(original)
        def writer(runtime_dir, *, config):
            public_config_projection(config)
            if owner.writer_calls != 0: raise RuntimeError('second_native_proxy_forbidden')
            result = original(runtime_dir, config=config); owner.writer_calls += 1
            runtime_dir = Path(runtime_dir)
            try:
                source = runtime_dir / '_skillopt_long_cap_observer.py'
                fd = os.open(source, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
                with os.fdopen(fd, 'wb') as handle: handle.write(owner.source)
                site = runtime_dir / 'sitecustomize.py'
                if not site.is_file() or site.is_symlink(): raise RuntimeError('invalid_native_sitecustomize')
                with site.open('a') as handle:
                    handle.write('\ntry:\n    from _skillopt_long_cap_observer import ChildCapObserver\n')
                    handle.write('    _skillopt_long_cap = ChildCapObserver(' + repr(str(owner.evidence)) + ', '
                                 + repr(owner.source_sha256) + ').install()\nexcept BaseException:\n    raise SystemExit(86) from None\n')
            except BaseException as primary:
                try: module.shutil.rmtree(runtime_dir)
                except BaseException as cleanup: primary.add_note('Long-observer cleanup failed: ' + type(cleanup).__name__)
                raise
            return result
        writer._skillopt_long_cap_runtime = True
        module._write_runtime_files = writer
        self.module, self.original, self.wrapper = module, original, writer
        return self

    def verify(self, *, proxy_pid, require_request):
        installed = json.loads((self.evidence / 'INSTALLED.json').read_bytes())
        passed = (self.writer_calls == 1 and installed.get('pid') == proxy_pid
                  and installed.get('source_sha256') == self.source_sha256
                  and installed.get('purpose') == 'single-long-synthetic-diagnostic')
        result = {'installed_actual_pid_verified': passed, 'source_sha256': self.source_sha256}
        if require_request:
            path = self.evidence / 'SDK_REQUEST_BUDGET.json'
            value = json.loads(path.read_bytes())
            caps = value.get('output_cap_fields', {})
            passed = (passed and value.get('pid') == proxy_pid and value.get('source_sha256') == self.source_sha256
                and value.get('model') == 'gpt-5.2' and value.get('reasoning_effort') == 'xhigh'
                and value.get('stream') is False and len(caps) == 1
                and all(type(v) is int and v == 32768 for v in caps.values())
                and value.get('sdk_max_retries') == 0
                and value.get('timeout') == dict.fromkeys(('connect','read','write','pool'),3600))
            result.update(request_budget_verified=bool(passed), budget_evidence_sha256=digest(path.read_bytes()))
        if not passed: raise RuntimeError('long_observer_identity_or_budget_not_verified')
        return result

    def uninstall(self):
        if self.module is not None:
            if self.module._write_runtime_files is not self.wrapper: raise RuntimeError('Long_runtime_owner_changed')
            self.module._write_runtime_files = self.original; self.module = None
