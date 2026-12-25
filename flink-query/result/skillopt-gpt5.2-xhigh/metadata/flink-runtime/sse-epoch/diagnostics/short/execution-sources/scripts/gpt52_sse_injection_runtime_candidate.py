"""Uninstalled outer writer for the separately reviewed host GPT52 SSE child.

Default disabled construction/import performs no I/O or native import. Only the
future root-approved controller supplies enabled=True after public pre-key gates.
Raw SSE stays in a separate .local vault; public evidence is whitelisted metadata.
"""
from __future__ import annotations
from functools import wraps
import hashlib
import json
import os
from pathlib import Path
import re
import uuid
from urllib.parse import urlsplit

NATIVE_SHA = '7177a2a41ea1d805e2dff4497448bc9141b722254ee4baf6a77e928c32a6308d'
PREBODY_PARENT_SHA = 'c840501202c333b29211bc1c73e86e0edc51fe5776c6f03a00dbc02bbdb25c89'
PREBODY_CHILD_SHA = '2fa7c9069427a090982344c67e959c0156aaf6746bf15a8eed786e4f4bfcd838'
ENDPOINT = 'https://maas.tatucloud.com/deployer/AZUREOPENAI-default/v1/chat/completions'
CHILD_NAME = '_skillopt_gpt52_sse_child.py'
PARENT_NAME = '_skillopt_gpt52_sse_parent.py'
BOOTSTRAP_NAME = '_skillopt_gpt52_sse_bootstrap.py'


class InjectionError(RuntimeError):
    pass


def require(ok, why):
    if not ok:
        raise InjectionError(why)


def encoded(value):
    return (json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(',', ':'), allow_nan=False) + '\n').encode()


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def file_sha(path):
    digest = hashlib.sha256()
    with path.open('rb') as handle:
        for block in iter(lambda: handle.read(1024 * 1024), b''):
            digest.update(block)
    return digest.hexdigest()


def write_new(path, data):
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL | getattr(os, 'O_NOFOLLOW', 0), 0o600)
    with os.fdopen(fd, 'wb') as handle:
        handle.write(data)
        handle.flush()
        os.fsync(handle.fileno())


def check_path(path, *, private=False):
    require(path.is_absolute(), 'absolute_evidence_path_required')
    for node in (path, *path.parents):
        require(not node.is_symlink(), 'symlink_evidence_path')
    if private:
        require('.local' in path.parts, 'raw_spool_must_be_local_vault')
    return path


def private_directory(path):
    check_path(path, private=True)
    require(not path.exists(), 'raw_spool_cannot_be_reused')
    missing = []
    node = path
    while not node.exists():
        missing.append(node); node = node.parent
    for node in reversed(missing):
        node.mkdir(mode=0o700)
    for node in (path, *path.parents):
        if '.local' not in node.parts:
            break
        mode = node.stat().st_mode
        require(node.stat().st_uid == os.getuid() and
                (mode & 0o022 == 0 if node.name == '.local' else mode & 0o077 == 0), 'private_vault_permissions')


def callback_projection(body):
    require(isinstance(body, dict), 'callback_body_not_object')
    rid, model = body.get('id'), body.get('model')
    require(isinstance(rid, str) and 0 < len(rid) <= 256 and isinstance(model, str) and model, 'callback_response_id_or_model_missing')
    usage = body.get('usage')
    require(isinstance(usage, dict) and all(type(usage.get(k)) is int and usage[k] >= 0
            for k in ('prompt_tokens','completion_tokens','total_tokens')) and usage['total_tokens'] > 0, 'callback_actual_usage_invalid')
    choices = body.get('choices'); require(isinstance(choices,list) and choices, 'callback_choices_missing')
    projected=[];seen=set()
    for choice in choices:
        require(isinstance(choice,dict) and type(choice.get('index')) is int and choice['index'] >= 0
                and choice['index'] not in seen and isinstance(choice.get('finish_reason'),str), 'callback_choice_identity_invalid')
        seen.add(choice['index']);message=choice.get('message');require(isinstance(message,dict),'callback_message_missing')
        calls=message.get('tool_calls') or [];require(isinstance(calls,list),'callback_tool_ids_invalid')
        ids=[c.get('id') if isinstance(c,dict) else None for c in calls]
        require(all(isinstance(x,str) and x for x in ids) and len(ids)==len(set(ids)), 'callback_tool_ids_invalid')
        projected.append({'index':choice['index'],'finish_reason':choice['finish_reason'],'tool_call_ids':ids})
    return {'response_id':rid,'model':model,'usage':{k:usage[k] for k in ('prompt_tokens','completion_tokens','total_tokens')},
            'choices':sorted(projected,key=lambda x:x['index'])}


class SSEInjectionRuntime:
    def __init__(self, directory, *, child_source, child_sha256, proxy_url, private_root, enabled=False):
        self.directory, self.child_path = Path(directory), Path(child_source)
        self.child_sha256, self.proxy_url = child_sha256, proxy_url
        self.private_root, self.enabled = Path(private_root), enabled
        self.module = self.original = self.wrapper = self.prebody = None
        self.original_stop = self.stop_wrapper = self.logger = None
        self.runtime_dir = self.proxy_process = None
        self.stop_capture_errors = []
        self.last_terminal = self.terminal_requests = None
        self.writer_calls, self.snapshot_count = 0, 0
        self.expected = None
        if not enabled:
            return
        require(self.directory.is_dir() and not self.directory.is_symlink(), 'existing_evidence_parent_required')
        check_path(self.directory); check_path(self.private_root, private=True)
        p = urlsplit(proxy_url)
        require(p.scheme == 'http' and p.hostname == '127.0.0.1' and p.port
                and not (p.username or p.password or p.query or p.fragment) and p.path in ('', '/'), 'public_loopback_proxy_required')
        self.evidence = self.directory / 'gateway-sse'
        require(not self.evidence.resolve().is_relative_to(self.private_root.resolve())
                and not self.private_root.resolve().is_relative_to(self.evidence.resolve()), 'private_public_paths_overlap')
        self.child = self.child_path.read_bytes()
        require(sha(self.child) == child_sha256, 'SSE_child_source_changed')
        compile(self.child, CHILD_NAME, 'exec')
        self.parent = Path(__file__).read_bytes(); self.parent_sha256 = sha(self.parent)
        private_directory(self.private_root)
        self.evidence.mkdir(mode=0o700, exist_ok=False)
        write_new(self.evidence / 'ORIGINAL_SSE_CHILD_SOURCE.py', self.child)
        write_new(self.evidence / 'ORIGINAL_SSE_PARENT_SOURCE.py', self.parent)

    def bootstrap(self, expected):
        # The only config read is the child's already-native config; projection
        # comes from the unchanged c840 helper and no keys enter new source.
        text = '''from pathlib import Path
import hashlib, json, os
import yaml
from _skillopt_prebody_parent_runtime import public_config_projection, encoded, write_new
_expected = json.loads(EXPECTED_JSON)
_root = Path(__file__).parent
_public = Path(PUBLIC_DIRECTORY)
_spool = Path(PRIVATE_DIRECTORY)
_class = _original = _wrapped = None
try:
    for _name, _digest in SOURCE_PINS.items():
        if hashlib.sha256((_root / _name).read_bytes()).hexdigest() != _digest:
            raise RuntimeError('sse_copied_source_changed')
    _before = json.loads((Path(PREBODY_DIRECTORY) / 'CHILD_INSTALLED.json').read_text())
    if (_before.get('pid') != os.getpid() or _before.get('installed') is not True
        or _before.get('child_source_sha256') != PREBODY_CHILD_SHA
        or _before.get('parent_source_sha256') != PREBODY_PARENT_SHA):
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
'''
        values = {'EXPECTED_JSON': repr(json.dumps(expected)), 'PUBLIC_DIRECTORY': repr(str(self.evidence)),
                  'PRIVATE_DIRECTORY': repr(str(self.private_root)), 'PREBODY_DIRECTORY': repr(str(self.prebody.evidence)),
                  'SOURCE_PINS': repr({CHILD_NAME: self.child_sha256, PARENT_NAME: self.parent_sha256}),
                  'PREBODY_CHILD_SHA': repr(PREBODY_CHILD_SHA), 'PREBODY_PARENT_SHA': repr(PREBODY_PARENT_SHA)}
        for name, value in values.items():
            text = text.replace(name, value)
        return text.encode()

    def install(self, module, *, prebody_owner):
        require(self.enabled and self.module is None, 'SSE_parent_not_explicitly_enabled_or_already_installed')
        require(file_sha(Path(module.__file__)) == NATIVE_SHA, 'native_runtime_source_changed')
        require(getattr(module, '_skillopt_log_retention_owner', None) is not None, 'logger_must_be_installed_first')
        require(prebody_owner.module is module and prebody_owner.wrapper is module._write_runtime_files
                and prebody_owner.parent_sha256 == PREBODY_PARENT_SHA and prebody_owner.child_sha256 == PREBODY_CHILD_SHA,
                'exact_prebody_owner_required')
        projection = prebody_owner.wrapper.__globals__.get('public_config_projection')
        require(callable(projection), 'prebody_projection_function_missing')
        self.prebody = prebody_owner
        original = module._write_runtime_files; original_stop = module.HostLiteLLMProcess.stop; owner = self
        require(getattr(original_stop, '_skillopt_sse_stop_owner', None) is None, 'SSE_stop_already_owned')
        self.logger = module._skillopt_log_retention_owner
        @wraps(original)
        def writer(runtime_dir, *, config):
            # Existing c840 is exclusively scoped to six aliases; use its pure
            # whitelist before touching the underlying native config writer.
            entries = config.get('model_list', [])
            aliases = projection.__globals__['ALIASES']
            target = any(e.get('model_name') in aliases or e.get('litellm_params', {}).get('model')
                         in ('openai/gpt-5.2', 'openai/chat_completions/gpt-5.2') for e in entries)
            if not target:
                return original(runtime_dir, config=config)
            require(owner.writer_calls == 0, 'one_dedicated_runtime_per_SSE_parent')
            owner.writer_calls += 1; runtime_dir = Path(runtime_dir)
            try:
                safe = projection(config)
                result = original(runtime_dir, config=config)
                owner.runtime_dir = runtime_dir.resolve()
                expected = {'child_source_sha256': owner.child_sha256, 'parent_source_sha256': owner.parent_sha256,
                            'public_config_projection_sha256': sha(encoded(safe).rstrip(b'\n')),
                            'proxy_url': owner.proxy_url}
                # c840.encoded has no trailing newline; keep its exact algorithm.
                require(prebody_owner.expected['public_config_projection_sha256'] == expected['public_config_projection_sha256']
                        and prebody_owner.expected['proxy_url'] == owner.proxy_url, 'prebody_projection_or_proxy_changed')
                owner.expected = expected
                code = owner.bootstrap(expected); owner.bootstrap_sha256 = sha(code)
                compile(code, BOOTSTRAP_NAME, 'exec')
                write_new(owner.evidence / 'EXPECTED_INSTALLATION.json', encoded(expected))
                write_new(owner.evidence / 'BOOTSTRAP_SOURCE.py', code)
                for name, data in ((CHILD_NAME, owner.child), (PARENT_NAME, owner.parent), (BOOTSTRAP_NAME, code)):
                    write_new(runtime_dir / name, data)
                site = runtime_dir / 'sitecustomize.py'
                require(site.is_file() and not site.is_symlink(), 'native_sitecustomize_missing_or_symlink')
                with site.open('a') as handle:
                    handle.write('\ntry:\n    import _skillopt_gpt52_sse_bootstrap\nexcept BaseException:\n    raise SystemExit(86) from None\n')
                return result
            except BaseException as primary:
                try:
                    if runtime_dir.exists(): module.shutil.rmtree(runtime_dir)
                except BaseException as cleanup:
                    primary.add_note('SSE injection cleanup failed: ' + type(cleanup).__name__)
                raise
        @wraps(original_stop)
        async def stop(process):
            if owner.runtime_dir is None or Path(process.runtime_dir).resolve() != owner.runtime_dir:
                return await original_stop(process)
            owner.proxy_process = process.process
            primary, result = None, None
            try:
                snapshot = owner.capture(proxy_process=process.process, phase='before-stop')
                if snapshot['failure_classes'] or not snapshot['requests'] or not all(r['complete'] for r in snapshot['requests']):
                    owner.stop_capture_errors.append('before_stop_capture_incomplete')
            except BaseException as error:
                owner.stop_capture_errors.append('before_stop_' + type(error).__name__)
                if not isinstance(error, Exception): primary = error
            try:
                result = await original_stop(process)
            except BaseException as error:
                primary = error  # Preserve native cleanup exception identity.
            finally:
                try:
                    owner.capture(proxy_process=process.process, phase='after-stop')
                except BaseException as error:
                    owner.stop_capture_errors.append('after_stop_' + type(error).__name__)
                    if primary is None and not isinstance(error, Exception): primary = error
            if primary is not None: raise primary
            return result
        writer._skillopt_sse_parent = self
        stop._skillopt_sse_stop_owner = self
        self.original, self.wrapper, self.module = original, writer, module
        self.original_stop, self.stop_wrapper = original_stop, stop
        module._write_runtime_files = writer
        module.HostLiteLLMProcess.stop = stop
        return self

    def verify_installation(self, *, proxy_pid):
        require(self.enabled and self.expected is not None and self.writer_calls == 1, 'SSE_runtime_not_written')
        prebody = self.prebody.verify_installation(proxy_pid=proxy_pid)
        require(prebody.get('installation_identity_verified') is True, 'prebody_installation_missing')
        for name in ('CHILD_INSTALLED.json','EXPECTED_INSTALLATION.json','BOOTSTRAP_SOURCE.py',
                     'ORIGINAL_SSE_CHILD_SOURCE.py','ORIGINAL_SSE_PARENT_SOURCE.py'):
            p = self.evidence / name
            require(p.is_file() and not p.is_symlink() and p.stat().st_mode & 0o077 == 0, 'SSE_evidence_missing_or_permissions')
        record = json.loads((self.evidence / 'CHILD_INSTALLED.json').read_bytes())
        require(type(proxy_pid) is int and proxy_pid > 1 and record.get('pid') == record.get('prebody_pid') == proxy_pid
                and record.get('installed') is True and record.get('child_source_sha256') == self.child_sha256
                and record.get('parent_source_sha256') == self.parent_sha256
                and record.get('bootstrap_source_sha256') == self.bootstrap_sha256
                and record.get('actual_config_projection_sha256') == self.expected['public_config_projection_sha256']
                and record.get('proxy_url') == self.proxy_url, 'SSE_actual_installation_identity_mismatch')
        for name, expected in (('ORIGINAL_SSE_CHILD_SOURCE.py',self.child_sha256),('ORIGINAL_SSE_PARENT_SOURCE.py',self.parent_sha256),('BOOTSTRAP_SOURCE.py',self.bootstrap_sha256)):
            require(file_sha(self.evidence/name) == expected, 'SSE_source_evidence_changed')
        require(json.loads((self.evidence/'EXPECTED_INSTALLATION.json').read_bytes()) == self.expected, 'SSE_expected_evidence_changed')
        return {'installation_identity_verified': True, 'actual_proxy_pid': proxy_pid,
                'child_source_sha256': self.child_sha256, 'parent_source_sha256': self.parent_sha256,
                'actual_config_projection_sha256': record['actual_config_projection_sha256']}

    def _requests(self, pid):
        require(self.private_root.stat().st_uid == os.getuid() and self.private_root.stat().st_mode & 0o077 == 0, 'private_spool_permissions_changed')
        results=[]
        for directory in sorted(self.private_root.iterdir()):
            check_path(directory,private=True)
            require(directory.is_dir() and directory.stat().st_uid == os.getuid() and directory.stat().st_mode & 0o077 == 0, 'unknown_private_spool_entry')
            require(uuid.UUID(directory.name).hex == directory.name, 'unknown_request_directory')
            record={'request_id': directory.name, 'complete': False, 'failure_classes': []}
            try:
                manifest = directory/'TRANSPORT.json'
                require(manifest.is_file() and not manifest.is_symlink() and manifest.stat().st_uid == os.getuid()
                        and manifest.stat().st_mode & 0o077 == 0, 'unfinished_or_unsafe_SSE_spool')
                manifest_raw=manifest.read_bytes();manifest_before=manifest.stat()
                data=json.loads(manifest_raw);rid=data.get('request_id')
                require(data.get('schema') == 'azure-gpt52-sse-candidate-v1' and rid == directory.name
                        and data.get('pid') == pid and data.get('source_sha256') == self.child_sha256,
                        'SSE_request_source_PID_identity')
                expected=data.get('files_sha256');require(isinstance(expected,dict), 'SSE_file_manifest_missing')
                actual={}
                for file in directory.iterdir():
                    require(file.is_file() and not file.is_symlink() and file.stat().st_uid == os.getuid() and file.stat().st_mode & 0o077 == 0, 'SSE_spool_member_invalid')
                    if file.name == 'TRANSPORT.json':continue
                    require(file.name in {'original-generation-body.json','upstream-decoded.sse','chunks.json','timing.json','aggregate-response.json','provider-usage.json'}
                            or re.fullmatch(r'actual-sdk-request-[0-9]{3}\.json',file.name), 'unapproved_private_spool_file')
                    before=file.stat();actual[file.name]=file_sha(file);after=file.stat()
                    require((before.st_size,before.st_mtime_ns)==(after.st_size,after.st_mtime_ns),'SSE_spool_changed_during_capture')
                require(actual == expected, 'SSE_spool_file_set_or_SHA_mismatch')
                require(data.get('status') == 'completed' and data.get('complete') is True
                        and data.get('error_class') is None and data.get('close_error_class') is None
                        and data.get('httpx_response_closed') is True
                        and type(data.get('sdk_prepared_count')) is int and type(data.get('aiohttp_post_send_count')) is int
                        and data['sdk_prepared_count'] == data['aiohttp_post_send_count'] == 1
                        and data.get('frontend_stream') is False and data.get('upstream_stream') is True
                        and data.get('native_retries_modified') is False and data.get('private_only') is True
                        and data.get('publication_allowed') is False
                        and data.get('request_response_headers_or_credentials_recorded') is False,
                        'SSE_incomplete_or_duplicate_transport')
                require({'actual-sdk-request-001.json','original-generation-body.json','upstream-decoded.sse',
                         'chunks.json','timing.json','aggregate-response.json','provider-usage.json'} <= actual.keys(), 'SSE_required_member_missing')
                timing=json.loads((directory/'timing.json').read_bytes())
                sdk,send=timing.get('sdk_prepared_requests'),timing.get('aiohttp_post_sends')
                require(isinstance(sdk,list) and isinstance(send,list) and len(sdk)==len(send)==1,'SSE_timing_event_counts')
                a,b=sdk[0],send[0]
                require(a.get('request_id') == b.get('request_id') == rid and a.get('pid') == b.get('pid') == pid
                        and a.get('endpoint') == b.get('endpoint') == ENDPOINT
                        and a.get('connection') == b.get('connection') == 'close'
                        and a.get('body_sha256') == b.get('body_sha256') == actual['actual-sdk-request-001.json']
                        and type(a.get('bytes')) is int and a['bytes'] > 0 and a['bytes'] == b.get('bytes')
                        and a['bytes'] == (directory/'actual-sdk-request-001.json').stat().st_size
                        and b.get('method') == 'POST' and type(b.get('sdk_prepared_ordinal')) is int and b['sdk_prepared_ordinal'] == 1,
                        'SSE_SDK_to_actual_POST_correlation')
                aggregate_raw=(directory/'aggregate-response.json').read_bytes()
                require(sha(aggregate_raw)==actual['aggregate-response.json'], 'SSE_aggregate_changed_during_capture')
                projection=callback_projection(json.loads(aggregate_raw))
                manifest_after=manifest.stat()
                require(file_sha(manifest)==sha(manifest_raw)
                        and (manifest_before.st_size,manifest_before.st_mtime_ns)==(manifest_after.st_size,manifest_after.st_mtime_ns),
                        'SSE_manifest_changed_during_capture')
                record.update(complete=True,files_sha256=actual,manifest_sha256=sha(manifest_raw),
                              sdk_prepared_count=1,aiohttp_post_send_count=1,callback_projection=projection)
            except Exception as error:
                record['failure_classes']=[str(error) if isinstance(error,InjectionError) else type(error).__name__]
            results.append(record)
        return results

    def owned_process(self, proxy_process=None):
        candidates = [r.get('process') for path, r in self.logger.records.items()
                      if self.runtime_dir is not None and Path(path).resolve() == self.runtime_dir and r.get('process') is not None]
        require(len(candidates) == 1, 'one_owned_SSE_proxy_process_required')
        if proxy_process is not None:
            require(proxy_process is candidates[0], 'wrong_SSE_proxy_process_handle')
        return candidates[0]

    def capture(self, *, proxy_process=None, phase):
        require(self.enabled and phase in ('before-stop','after-stop','terminal'), 'invalid_capture_phase')
        proxy_process = self.owned_process(proxy_process)
        errors=[]
        try:installed=self.verify_installation(proxy_pid=proxy_process.pid)
        except Exception as error:installed={'installation_identity_verified':False};errors.append(type(error).__name__)
        try:requests=self._requests(proxy_process.pid)
        except Exception as error:requests=[];errors.append(type(error).__name__)
        self.snapshot_count+=1
        value={'schema':'SSE-parent-safe-capture-v1','phase':phase,'proxy_pid':proxy_process.pid,
               'proxy_exited':proxy_process.poll() is not None,'installation':installed,
               'requests':requests,'failure_classes':errors,'raw_local_only':True,'publication_approved':False}
        path=self.evidence/('SNAPSHOT_%04d_%s.json'%(self.snapshot_count,phase));write_new(path,encoded(value))
        return {**value,'snapshot_file':str(path),'snapshot_sha256':file_sha(path)}

    def terminal_gate(self, *, proxy_process=None, expected_requests):
        snapshot=self.capture(proxy_process=proxy_process,phase='terminal')
        passed=(type(expected_requests) is int and expected_requests>0 and snapshot['proxy_exited']
                and snapshot['installation']['installation_identity_verified'] and not snapshot['failure_classes']
                and not self.stop_capture_errors
                and len(snapshot['requests'])==expected_requests and all(r['complete'] for r in snapshot['requests']))
        gate={'passed':bool(passed),'expected_requests':expected_requests,'actual_requests':len(snapshot['requests']),
              'failure_classes':[] if passed else ['SSE_terminal_evidence_incomplete'],
              'snapshot_sha256':snapshot['snapshot_sha256'],'stop_capture_errors':list(self.stop_capture_errors),'raw_local_only':True,'formal_execution_approved':False}
        write_new(self.evidence/'SSE_TERMINAL_GATE.json',encoded(gate))
        self.last_terminal, self.terminal_requests = gate, snapshot['requests']
        return gate

    def callback_gate(self, exchanges):
        gate={'passed':False,'failure_classes':[],'matched_responses':0,'raw_local_only':True}
        try:
            require(self.last_terminal is not None and self.last_terminal['passed'] is True, 'SSE_terminal_gate_required_before_callbacks')
            process=self.owned_process()
            require(process.poll() is not None, 'SSE_proxy_still_running')
            current=self._requests(process.pid)
            require(current==self.terminal_requests, 'SSE_spool_changed_after_terminal_gate')
            expected={}
            for request in current:
                projection=request['callback_projection'];rid=projection['response_id']
                require(rid not in expected, 'duplicate_SSE_response_id')
                expected[rid]=projection
            require(isinstance(exchanges,list) and len(exchanges)==len(expected), 'native_callback_count_mismatch')
            observed={}
            for exchange in exchanges:
                require(isinstance(exchange,dict) and exchange.get('error') is None, 'native_callback_error')
                response=exchange.get('response')
                require(isinstance(response,dict) and response.get('status_code')==200 and response.get('error') is None, 'native_callback_non200')
                projection=callback_projection(response.get('body'));rid=projection['response_id']
                require(rid not in observed, 'duplicate_native_callback_response_id')
                observed[rid]=projection
            require(observed==expected, 'SSE_native_callback_projection_mismatch')
            gate.update(passed=True,matched_responses=len(expected))
        except Exception as error:
            gate['failure_classes']=[str(error) if isinstance(error,InjectionError) else type(error).__name__]
        write_new(self.evidence/'SSE_CALLBACK_GATE.json',encoded(gate))
        return gate

    def uninstall(self):
        if self.module is not None:
            require(self.module._write_runtime_files is self.wrapper
                    and self.module.HostLiteLLMProcess.stop is self.stop_wrapper,'SSE_writer_or_stop_owner_changed')
            self.module._write_runtime_files=self.original
            self.module.HostLiteLLMProcess.stop=self.original_stop
            self.module=None
