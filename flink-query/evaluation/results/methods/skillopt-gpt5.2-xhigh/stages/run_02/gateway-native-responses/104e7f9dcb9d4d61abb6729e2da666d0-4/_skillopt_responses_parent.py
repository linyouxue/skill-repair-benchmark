"""Opt-in native Responses writer/bootstrap owner; stdlib-only, no import I/O.

No process, credentials, network, model request or execution permit is created.
Install only after the independently reviewed 6f9 native log-retention owner.
The generated native callback source is never edited or pre-imported here.
"""
from copy import deepcopy
from functools import wraps
import hashlib
import importlib.util
import inspect
import json
import os
from pathlib import Path
import stat
import sys
from urllib.parse import urlsplit
from urllib.request import proxy_bypass_environment
import uuid

BASE = 'https://maas.tatucloud.com/deployer/AIHUBMIX-default/v1'
ENDPOINT = BASE + '/responses'
FRONT = 'benchflow-ai360-gpt-5.2-responses-bridge'
ALIASES = frozenset((FRONT, 'gpt-5.2-responses-bridge'))
ALL_ALIASES = ALIASES | {'benchflow-ai360-gpt-5.2', 'openai/benchflow-ai360-gpt-5.2', 'gpt-5.2', 'openai/gpt-5.2'}
ROLES = {'capture': '_skillopt_responses_capture.py', 'post': '_skillopt_responses_post.py', 'plane': '_skillopt_responses_plane.py'}
PINS = {'capture': '6cf23222566ea1d6c869d99f984c93d01950f9ba88a5a3e0a01a5273fcbd7532', 'post': 'f1b9e1a8702f2e8f43c81f9c5688a3b2a680db8fa9d75fe7d8f3deae91043686', 'plane': 'd2b775d972bc7f578da4c6b1ab35d4a13078584d85266d4d45d4b555d45c4b19'}
CALLBACK_MODULE = 'benchflow_litellm_callback'
CALLBACK_REF = CALLBACK_MODULE + '.proxy_handler_instance'
NATIVE_RUNTIME_SHA = '7177a2a41ea1d805e2dff4497448bc9141b722254ee4baf6a77e928c32a6308d'
NATIVE_LOGGING_SHA = '70e7029deb03bc0a6d3de72d9f2edadbf269c3579193b5f6c269a07bac3d6681'
LOG_OWNER_SHA = '6f9fffcac6dca44a9874f11db4738b085c367590729a9e773da459860e4715cd'
RESOLVER_SHA = '35e69f27ada373a2133dd321c02cae89efec33e4d09048a6a66a0c77814c0cd5'
CALLBACK_UTILS_SHA = '732bc00b9cbe9cc75def775d923639a948f9b8f8bfc18159f98959fb11fe10e9'
CHILD_STATE = None


class RuntimeInjectionError(RuntimeError):
    pass


def require(ok, code):
    if not ok:
        raise RuntimeInjectionError(code)


def digest(raw):
    return hashlib.sha256(raw).hexdigest()


def encoded(value):
    return json.dumps(value, sort_keys=True, separators=(',', ':'), ensure_ascii=False, allow_nan=False).encode()


def write_new(path, raw):
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL | getattr(os, 'O_NOFOLLOW', 0), 0o600)
    with os.fdopen(fd, 'wb') as handle:
        handle.write(raw)
        handle.flush()
        os.fsync(handle.fileno())


def private_dir(path):
    path = Path(path)
    require(path.is_absolute() and '..' not in path.parts, 'absolute_directory_required')
    missing = []
    for parent in (path, *path.parents):
        if parent.exists() or parent.is_symlink():
            mode = parent.lstat()
            require(stat.S_ISDIR(mode.st_mode) and not stat.S_ISLNK(mode.st_mode), 'unsafe_directory_ancestor')
            if mode.st_uid == os.geteuid():
                require(not mode.st_mode & 0o022, 'writable_directory_ancestor')
        else:
            missing.append(parent)
    for parent in reversed(missing):
        parent.mkdir(mode=0o700)
    mode = path.stat()
    require(mode.st_uid == os.geteuid() and stat.S_IMODE(mode.st_mode) == 0o700, 'owned0700_required')
    return path


def safe_proxy(value):
    parsed = urlsplit(value)
    require(parsed.scheme == 'http' and parsed.hostname == '127.0.0.1' and parsed.port is not None
            and not parsed.username and not parsed.password and parsed.path in ('', '/')
            and not parsed.query and not parsed.fragment, 'unauthenticated_loopback_HTTP_proxy_required')
    return value


def public_config_projection(config):
    """Validate scoped values BEFORE returning a fixed, credential-free projection."""
    entries = config.get('model_list')
    require(type(entries) is list and len(entries) == 6, 'exact_native_six_aliases_required')
    seen, result = set(), []
    for item in entries:
        require(type(item) is dict, 'native_alias_entry')
        name, params = item.get('model_name'), item.get('litellm_params')
        require(name in ALL_ALIASES and name not in seen and type(params) is dict, 'native_alias_identity')
        seen.add(name)
        require(params.get('api_base') == BASE, 'exact_AIHub_scope_required')
        require(type(params.get('timeout')) is int and params['timeout'] == 3600, 'existing_timeout3600_required')
        expected_models = {'openai/chat_completions/gpt-5.2', 'openai/gpt-5.2'} if name in ALIASES else {'openai/gpt-5.2'}
        require(params.get('model') in expected_models, 'plain_GPT52_model_required')
        headers = params.get('extra_headers')
        require(type(headers) is dict and all(type(k) is str for k in headers), 'native_headers_shape')
        require([v for k, v in headers.items() if k.lower() == 'connection'] == ['close'], 'existing_connection_close_required')
        result.append({'alias': name, 'model': params['model'], 'api_base': BASE, 'timeout': 3600, 'connection': 'close'})
    require(seen == ALL_ALIASES, 'exact_six_alias_set')
    router = config.get('router_settings', {})
    require(type(router.get('num_retries')) is int and router['num_retries'] == 0
            and router.get('disable_cooldowns') is True, 'native_router_retry_policy')
    require(config.get('litellm_settings', {}).get('callbacks') == [CALLBACK_REF], 'native_callback_reference_required')
    return {'aliases': result, 'callback_reference': CALLBACK_REF, 'router_num_retries': 0, 'disable_cooldowns': True}


def native_responses_config(config):
    public_config_projection(config)
    changed = deepcopy(config)
    for item in changed['model_list']:
        if item['model_name'] in ALIASES:
            require(item['litellm_params']['model'] == 'openai/chat_completions/gpt-5.2', 'unexpected_native_Responses_prefix')
            item['litellm_params']['model'] = 'openai/gpt-5.2'
    return changed


def _module(name, path):
    require(name not in sys.modules, 'module_already_loaded')
    spec = importlib.util.spec_from_file_location(name, path)
    value = importlib.util.module_from_spec(spec)
    sys.modules[name] = value
    try:
        spec.loader.exec_module(value)
    except BaseException:
        if sys.modules.get(name) is value:
            del sys.modules[name]
        raise
    return value


def _restore_pairs(pairs):
    changed = []
    for target, name, original, replacement in reversed(pairs):
        try:
            if getattr(target, name) is replacement:
                setattr(target, name, original)
            else:
                changed.append(name)
        except BaseException as exc:
            changed.append(name+':'+type(exc).__name__)
    return changed


def _child_error(root, exc, phase):
    try:
        write_new(root/'CHILD_STARTUP_ERROR.json', encoded({'installed': False, 'phase': phase,
                  'error_class': type(exc).__name__, 'credentials_or_config_values_saved': False}))
    except BaseException:
        pass


class NoRedirectSend:
    """Install before capture so its original send cannot internally redirect."""
    def __init__(self):
        self.client_class, self.original, self.wrapper = None, None, None

    def install(self, client_class):
        require(self.original is None and not getattr(client_class.send, '_skillopt_native_responses_no_redirect', False), 'no_redirect_already_owned')
        self.client_class, self.original = client_class, client_class.send
        original = self.original
        @wraps(original)
        async def send(client, request, *args, **kwargs):
            if request.method == 'POST' and str(request.url) == ENDPOINT:
                kwargs['follow_redirects'] = False
            return await original(client, request, *args, **kwargs)
        send._skillopt_native_responses_no_redirect = self
        self.wrapper = send
        client_class.send = send

    def restore(self):
        require(self.client_class is not None and self.client_class.send is self.wrapper, 'no_redirect_ownership_changed')
        self.client_class.send = self.original


def restore_child():
    """Explicit offline/lifecycle rollback; never overwrites a foreign hook."""
    global CHILD_STATE
    state = CHILD_STATE
    require(state is not None, 'child_not_installed')
    errors = []
    if state.get('capture') is not None and state['capture'].originals is not None:
        try:
            state['capture'].restore()
        except BaseException as exc:
            errors.append(type(exc).__name__)
    if state.get('no_redirect') is not None:
        try:
            state['no_redirect'].restore()
        except BaseException as exc:
            errors.append(type(exc).__name__)
    errors.extend(_restore_pairs(state['resolver_pairs']))
    CHILD_STATE = None
    require(not errors, 'child_restore_ownership_changed')


def activate_child(plan_path):
    """Install lazy exact native callback resolution, not a second callback class."""
    global CHILD_STATE
    require(CHILD_STATE is None, 'single_child_activation_required')
    plan_path = Path(plan_path)
    root = plan_path.parent
    state = {'capture': None, 'callback': None, 'resolver_pairs': [], 'plan': None, 'no_redirect': None, 'failure_class': None}
    try:
        require(plan_path.is_absolute() and not plan_path.is_symlink(), 'absolute_bootstrap_plan')
        plan = json.loads(plan_path.read_bytes())
        require(set(plan) == {'files_sha256', 'expected_proxy', 'public_config_projection', 'private_capture_root', 'callback_source_sha256', 'config_sha256'}, 'bootstrap_plan_shape')
        state['plan'] = plan
        for name, expected in plan['files_sha256'].items():
            require(Path(name).name == name and type(expected) is str and len(expected) == 64, 'child_source_path')
            path = root/name
            require(not path.is_symlink() and digest(path.read_bytes()) == expected, 'child_source_hash_mismatch')
        for role, name in ROLES.items():
            require(plan['files_sha256'].get(name) == PINS[role], 'exact_child_component_pin')
        callback_path = root/(CALLBACK_MODULE+'.py')
        require(not callback_path.is_symlink() and digest(callback_path.read_bytes()) == plan['callback_source_sha256'], 'native_callback_source_changed')
        proxy = safe_proxy(plan['expected_proxy'])
        require('DISABLE_AIOHTTP_TRUST_ENV' not in os.environ, 'aiohttp_proxy_environment_disable_forbidden')
        require(all(os.environ.get(name) == proxy for name in ('HTTP_PROXY', 'HTTPS_PROXY', 'http_proxy', 'https_proxy')), 'child_proxy_environment_mismatch')
        require(not any(name in os.environ for name in ('SSL_CERT_FILE', 'SSL_CERT_DIR', 'SSLKEYLOGFILE', 'REQUESTS_CA_BUNDLE', 'CURL_CA_BUNDLE', 'PYTHONHTTPSVERIFY')), 'TLS_override_forbidden')
        bypass = os.environ.get('NO_PROXY', '')+','+os.environ.get('no_proxy', '')
        require(not proxy_bypass_environment('maas.tatucloud.com', {'no': bypass})
                and not proxy_bypass_environment('maas.tatucloud.com:443', {'no': bypass}), 'target_proxy_bypass_forbidden')
        import yaml
        config_path = root/'config.yaml'
        require(not config_path.is_symlink() and digest(config_path.read_bytes()) == plan['config_sha256']
                and public_config_projection(yaml.safe_load(config_path.read_bytes())) == plan['public_config_projection'], 'child_config_projection_mismatch')
        capture = _module('_skillopt_responses_capture', root/ROLES['capture'])
        post = _module('_skillopt_responses_post', root/ROLES['post'])
        plane = _module('_skillopt_responses_plane', root/ROLES['plane'])
        from litellm.proxy import proxy_server
        from litellm.proxy.common_utils import callback_utils
        from litellm.proxy.common_request_processing import ProxyBaseLLMRequestProcessing
        from litellm.proxy.types_utils import utils as resolver_module
        from litellm.llms.custom_httpx.http_handler import AsyncHTTPHandler
        require(digest(Path(resolver_module.__file__).read_bytes()) == RESOLVER_SHA
                and digest(Path(callback_utils.__file__).read_bytes()) == CALLBACK_UTILS_SHA, 'native_callback_loader_source_changed')
        originals = (proxy_server.get_instance_fn, callback_utils.get_instance_fn)
        require(all(fn is resolver_module.get_instance_fn for fn in originals), 'native_callback_resolver_alias_changed')
        def install_resolver(original):
            @wraps(original)
            def resolve(value, config_file_path=None):
                if value != CALLBACK_REF or config_file_path is None or Path(config_file_path).resolve() != config_path.resolve():
                    return original(value=value, config_file_path=config_file_path)
                require(state['failure_class'] is None, 'prior_callback_startup_failure_latched')
                try:
                    require(digest(callback_path.read_bytes()) == plan['callback_source_sha256'], 'callback_source_changed_before_resolve')
                    require(digest(config_path.read_bytes()) == plan['config_sha256'], 'config_changed_before_callback_resolve')
                except BaseException as exc:
                    state['failure_class'] = type(exc).__name__
                    _child_error(root, exc, 'callback_source_or_config')
                    raise
                if state['callback'] is not None:
                    require(state['capture'] is not None and state['capture'].originals is not None,
                            'callback_capture_owner_lost')
                    for target, name, _, replacement in state['capture'].originals:
                        require(getattr(target, name) is replacement, 'callback_capture_hook_changed')
                    return state['callback']
                # Native get_instance_fn(config_file_path) executes the native
                # module by spec. Its returned object, not an importlib-created
                # second instance/class, is the ONLY class we wrap.
                try:
                    instance = original(value=value, config_file_path=config_file_path)
                except BaseException as exc:
                    state['failure_class'] = type(exc).__name__
                    _child_error(root, exc, 'native_callback_loader')
                    raise
                owner = capture.ResponsesCapture(private_root=plan['private_capture_root'], frontend_alias=FRONT,
                    post_factory=post.make_wrapper, plane_guard=plane, enabled=True)
                import httpx
                no_redirect = NoRedirectSend()
                try:
                    no_redirect.install(httpx.AsyncClient)
                    state['no_redirect'] = no_redirect
                    owner.install(proxy_module=proxy_server, processing_class=ProxyBaseLLMRequestProcessing,
                                  logger_class=type(instance), http_handler_class=AsyncHTTPHandler)
                    state['capture'], state['callback'] = owner, instance
                    write_new(root/'CHILD_INSTALLED.json', encoded({
                        'schema': 'native-Responses-child-installation-v2', 'installed': True, 'pid': os.getpid(),
                        'files_sha256': plan['files_sha256'], 'public_config_projection': plan['public_config_projection'],
                        'native_callback_source_sha256': plan['callback_source_sha256'], 'native_callback_instance_reused': True,
                        'native_callback_loader_source_sha256': RESOLVER_SHA, 'native_callback_utils_source_sha256': CALLBACK_UTILS_SHA,
                        'native_callback_resolved_from_exact_config_pair': True, 'capture_hook_count': len(owner.originals),
                        'exact_target_POST_no_redirect_installed': True, 'target_redirects_followed': False,
                        'expected_proxy_environment_verified': True, 'actual_proxy_route_proven': False,
                        'aiohttp_environment_proxy_not_disabled': True,
                        'Chat_SSE_or_prebody_installed': False, 'formal_execution_approved': False}))
                except BaseException as exc:
                    state['failure_class'] = type(exc).__name__
                    _child_error(root, exc, 'capture_installation')
                    if owner.originals is not None:
                        try:
                            owner.restore()
                        except BaseException as restore_error:
                            state.setdefault('rollback_error_classes', []).append(type(restore_error).__name__)
                    if state['no_redirect'] is not None:
                        try:
                            state['no_redirect'].restore()
                            state['no_redirect'] = None
                        except BaseException as restore_error:
                            state.setdefault('rollback_error_classes', []).append(type(restore_error).__name__)
                    state['capture'], state['callback'] = None, None
                    raise
                return instance
            return resolve
        for target, old in zip((proxy_server, callback_utils), originals):
            replacement = install_resolver(old)
            setattr(target, 'get_instance_fn', replacement)
            state['resolver_pairs'].append((target, 'get_instance_fn', old, replacement))
        CHILD_STATE = state
        # This is not CHILD_INSTALLED: actual callback config resolution must
        # occur before health may attest that all seven capture hooks exist.
        return state
    except BaseException as exc:
        if state.get('capture') is not None and state['capture'].originals is not None:
            try:
                state['capture'].restore()
            except BaseException:
                pass
        if state.get('no_redirect') is not None:
            try:
                state['no_redirect'].restore()
            except BaseException:
                pass
        _restore_pairs(state['resolver_pairs'])
        _child_error(root, exc, 'bootstrap_activation')
        raise


class _SnapshotShutil:
    def __init__(self, original, owner):
        self.original, self.owner = original, owner

    def rmtree(self, path, *args, **kwargs):
        # Evidence failure must not prevent native credential-config deletion.
        try:
            self.owner.safe_snapshot(path, 'immediately_before_native_rmtree')
        finally:
            return self.original.rmtree(path, *args, **kwargs)

    def __getattr__(self, name):
        return getattr(self.original, name)


class NativeResponsesRuntime:
    def __init__(self, *, components, public_root, private_root, expected_proxy,
                 native_source_sha256=NATIVE_RUNTIME_SHA, logging_source_sha256=NATIVE_LOGGING_SHA):
        self.components = components
        self.public_root, self.private_root = Path(public_root), Path(private_root)
        self.expected_proxy = expected_proxy
        self.native_source_sha256, self.logging_source_sha256 = native_source_sha256, logging_source_sha256
        self.records, self.errors, self.originals = {}, [], None
        self.log_owner = None

    def _index(self):
        data = {'schema': 'native-Responses-runtime-injection-index-v1', 'errors': self.errors,
                'runtimes': [{k: deepcopy(v) for k, v in row.items() if k not in ('process', 'private_capture_root')} for row in self.records.values()],
                'no_171_grade_or_provider_stability_claim': True, 'formal_execution_approved': False}
        tmp = self.public_root/('.index-'+uuid.uuid4().hex+'.tmp')
        write_new(tmp, encoded(data))
        tmp.replace(self.public_root/'NATIVE_RESPONSES_RUNTIME.json')

    def safe_snapshot(self, runtime_dir, phase):
        key = str(Path(runtime_dir).resolve())
        if key not in self.records:
            return
        try:
            self.snapshot(runtime_dir, phase)
        except BaseException as exc:
            self.errors.append({'runtime_id': self.records[key]['id'], 'phase': phase, 'error_class': type(exc).__name__})
            try:
                self._index()
            except Exception:
                pass

    def snapshot(self, runtime_dir, phase):
        key = str(Path(runtime_dir).resolve())
        record = self.records[key]
        number = len(record['captures'])+1
        out = private_dir(self.public_root/(record['id']+'-'+str(number)))
        files, private_files = {}, {}
        for name in (*ROLES.values(), '_skillopt_responses_parent.py', '_skillopt_responses_bootstrap.py',
                     'sitecustomize.py', 'benchflow_litellm_bedrock_patch.py', 'CHILD_INSTALLED.json', 'CHILD_STARTUP_ERROR.json', CALLBACK_MODULE+'.py'):
            path = Path(key)/name
            if path.is_file() and not path.is_symlink():
                raw = path.read_bytes()
                write_new(out/name, raw)
                files[name] = digest(raw)
        callback = Path(key)/'callback.jsonl'
        if callback.is_file() and not callback.is_symlink():
            raw = callback.read_bytes()
            write_new(Path(record['private_capture_root'])/('native-callback-%03d.jsonl' % number), raw)
        # Bootstrap plan contains a private path; retain its raw bytes privately
        # and put only its hash in the public snapshot.
        plan = Path(key)/'RESPONSES_BOOTSTRAP_PLAN.json'
        if plan.is_file() and not plan.is_symlink():
            raw = plan.read_bytes()
            write_new(Path(record['private_capture_root'])/('bootstrap-plan-%03d.json' % number), raw)
        process = record.get('process')
        exited = process is not None and process.poll() is not None
        root = Path(record['private_capture_root'])
        for path in root.rglob('*'):
            require(not path.is_symlink(), 'private_evidence_symlink')
            if path.is_file():
                raw = path.read_bytes()
                private_files[str(path.relative_to(root))] = {'sha256': digest(raw), 'bytes': len(raw)}
        capture = {'phase': phase, 'proxy_process_exited': exited, 'files_sha256': files,
                   'private_files_hash_only': private_files, 'config_or_Env_copied': False,
                   'native_runtime_dir_still_present': Path(key).exists()}
        write_new(out/'SNAPSHOT.json', encoded(capture))
        record['captures'].append(capture)
        self._index()

    def install(self, native, logging_module, log_owner):
        require(self.originals is None and set(self.components) == set(ROLES), 'exact_components_required')
        require(self.native_source_sha256 == NATIVE_RUNTIME_SHA and self.logging_source_sha256 == NATIVE_LOGGING_SHA
                and digest(Path(native.__file__).read_bytes()) == NATIVE_RUNTIME_SHA
                and digest(Path(logging_module.__file__).read_bytes()) == NATIVE_LOGGING_SHA, 'native_source_pin')
        require(log_owner.module is native and log_owner.originals is not None
                and getattr(native, '_skillopt_log_retention_owner', None) is log_owner
                and log_owner.installation_purpose in ('provider-diagnostic', 'formal-trial')
                and digest(Path(inspect.getfile(type(log_owner))).read_bytes()) == LOG_OWNER_SHA, 'reviewed_log_owner_must_precede_parent')
        start, writer, health, stop, old_shutil = log_owner.originals
        require(getattr(native._start_host_litellm, '__wrapped__', None) is start
                and getattr(native._write_runtime_files, '__wrapped__', None) is writer
                and getattr(native._poll_host_health, '__wrapped__', None) is health
                and getattr(native.HostLiteLLMProcess.stop, '__wrapped__', None) is stop
                and getattr(native.shutil, 'owner', None) is log_owner
                and getattr(native.shutil, 'original', None) is old_shutil,
                'only_reviewed_log_retention_layer_before_native_parent')
        require(getattr(native, '_skillopt_native_responses_parent', None) is None, 'parent_already_installed')
        safe_proxy(self.expected_proxy)
        private_dir(self.public_root)
        require('.local' in self.private_root.parts, 'private_vault_under_local_required')
        private_dir(self.private_root)
        require(not self.public_root.resolve().is_relative_to(self.private_root.resolve())
                and not self.private_root.resolve().is_relative_to(self.public_root.resolve()), 'private_public_overlap')
        raw_sources = {}
        for role, spec in self.components.items():
            path = Path(spec['file'])
            require(spec['sha256'] == PINS[role] and not path.is_symlink(), 'exact_component_pin')
            raw = path.read_bytes()
            require(digest(raw) == PINS[role], 'component_source_pin')
            raw_sources[role] = raw
        # Stdlib-only parser module, no native import and no installation.
        parser_name = '_skillopt_responses_parent_parser_'+uuid.uuid4().hex
        parser = _module(parser_name, self.components['capture']['file'])
        old_write, old_health, old_stop = native._write_runtime_files, native._poll_host_health, native.HostLiteLLMProcess.stop
        old_shutil, old_metadata = native.shutil, logging_module._exchange_metadata
        owner = self

        @wraps(old_write)
        def writer(runtime_dir, *, config):
            changed = native_responses_config(config)
            root = Path(runtime_dir)
            require(root.is_absolute() and '..' not in root.parts, 'absolute_native_runtime_required')
            identity = uuid.uuid4().hex
            private = private_dir(owner.private_root/identity)
            record = {'id': identity, 'private_capture_root': str(private), 'captures': [],
                      'projection': public_config_projection(changed), 'process_pid': None, 'process': None,
                      'writer_returned': False, 'child_health_verified': False}
            key = str(root.resolve())
            require(key not in owner.records, 'runtime_dir_reuse_forbidden')
            require(not root.is_symlink() and (not root.exists() or not any(root.iterdir())), 'native_runtime_must_start_empty')
            owner.records[key] = record
            try:
                result = old_write(runtime_dir, config=changed)
                require(type(result) is tuple and len(result) == 3
                        and tuple(Path(v).name for v in result) == ('config.yaml', CALLBACK_MODULE+'.py', 'benchflow_litellm_bedrock_patch.py'), 'native_writer_tuple_changed')
                callback_sha = digest((root/(CALLBACK_MODULE+'.py')).read_bytes())
                file_hashes = {}
                for role, raw in raw_sources.items():
                    write_new(root/ROLES[role], raw)
                    file_hashes[ROLES[role]] = digest(raw)
                parent_raw = Path(__file__).read_bytes()
                write_new(root/'_skillopt_responses_parent.py', parent_raw)
                file_hashes['_skillopt_responses_parent.py'] = digest(parent_raw)
                bootstrap = b"from _skillopt_responses_parent import activate_child\nfrom pathlib import Path\nactivate_child(Path(__file__).with_name('RESPONSES_BOOTSTRAP_PLAN.json'))\n"
                write_new(root/'_skillopt_responses_bootstrap.py', bootstrap)
                file_hashes['_skillopt_responses_bootstrap.py'] = digest(bootstrap)
                plan = {'files_sha256': file_hashes, 'expected_proxy': owner.expected_proxy,
                        'public_config_projection': record['projection'], 'private_capture_root': str(private),
                        'callback_source_sha256': callback_sha, 'config_sha256': digest((root/'config.yaml').read_bytes())}
                plan_raw = encoded(plan)
                write_new(root/'RESPONSES_BOOTSTRAP_PLAN.json', plan_raw)
                original_site = (root/'sitecustomize.py').read_bytes()
                checks = dict(file_hashes)
                checks['RESPONSES_BOOTSTRAP_PLAN.json'] = digest(plan_raw)
                checks[CALLBACK_MODULE+'.py'] = callback_sha
                suffix = ("\n# Reviewed native Responses bootstrap after original native Bedrock patch.\n"
                    "try:\n import sys as _s\n _s.dont_write_bytecode=True\n import hashlib as _h\n from pathlib import Path as _P\n"
                    " _r=_P(__file__).parent\n _checks="+repr(checks)+"\n"
                    " for _n,_v in _checks.items():\n  if (_r/_n).is_symlink() or _h.sha256((_r/_n).read_bytes()).hexdigest()!=_v: raise RuntimeError('bootstrap_source_hash_mismatch')\n"
                    " import _skillopt_responses_bootstrap\n"
                    "except BaseException as _e:\n import os as _o\n"
                    " _s.stderr.write('NativeResponsesBootstrapError:'+type(_e).__name__+'\\n');_s.stderr.flush();_o._exit(78)\n").encode()
                (root/'sitecustomize.py').write_bytes(original_site+suffix)
                record.update(files_sha256=file_hashes, callback_source_sha256=callback_sha,
                              config_sha256=plan['config_sha256'],
                              original_sitecustomize_sha256=digest(original_site), writer_returned=True)
                owner.safe_snapshot(root, 'writer_prestart')
                require(not owner.errors, 'writer_evidence_failed')
                return result  # preserve the exact original tuple object
            except BaseException as exc:
                owner.errors.append({'runtime_id': identity, 'phase': 'writer', 'error_class': type(exc).__name__})
                owner.safe_snapshot(root, 'writer_partial')
                raise

        @wraps(old_health)
        async def health(process, *args, **kwargs):
            key = str(process.runtime_dir.resolve())
            if key in owner.records:
                owner.records[key]['process'] = process.process
                owner.records[key]['process_pid'] = process.process.pid
            try:
                result = await old_health(process, *args, **kwargs)
                require(key in owner.records, 'unregistered_runtime')
                row = owner.records[key]
                require(key in log_owner.records, 'native_runtime_missing_from_log_retention_owner')
                require(all(not (process.runtime_dir/name).is_symlink()
                            and digest((process.runtime_dir/name).read_bytes()) == expected
                            for name, expected in row['files_sha256'].items())
                        and digest((process.runtime_dir/(CALLBACK_MODULE+'.py')).read_bytes()) == row['callback_source_sha256'],
                        'runtime_source_changed_before_health_return')
                require(digest((process.runtime_dir/'config.yaml').read_bytes()) == row['config_sha256'],
                        'runtime_config_changed_before_health_return')
                installation = json.loads((process.runtime_dir/'CHILD_INSTALLED.json').read_bytes())
                require(installation.get('installed') is True and installation.get('pid') == process.process.pid
                        and installation.get('files_sha256') == row['files_sha256']
                        and installation.get('public_config_projection') == row['projection']
                        and installation.get('native_callback_source_sha256') == row['callback_source_sha256']
                        and installation.get('native_callback_instance_reused') is True
                        and installation.get('native_callback_resolved_from_exact_config_pair') is True
                        and installation.get('exact_target_POST_no_redirect_installed') is True
                        and installation.get('target_redirects_followed') is False
                        and installation.get('capture_hook_count') == 8, 'child_attestation_missing_or_mismatched')
                row['child_health_verified'] = True
                return result
            except BaseException as exc:
                if key in owner.records:
                    owner.errors.append({'runtime_id': owner.records[key]['id'], 'phase': 'health', 'error_class': type(exc).__name__})
                raise
            finally:
                owner.safe_snapshot(process.runtime_dir, 'after_health')

        @wraps(old_stop)
        async def stop(process):
            owner.safe_snapshot(process.runtime_dir, 'before_native_stop')
            try:
                return await old_stop(process)
            except BaseException as exc:
                key = str(process.runtime_dir.resolve())
                if key in owner.records:
                    owner.errors.append({'runtime_id': owner.records[key]['id'], 'phase': 'stop', 'error_class': type(exc).__name__})
                raise
            finally:
                owner.safe_snapshot(process.runtime_dir, 'after_native_stop')

        replacements = [(native, '_write_runtime_files', old_write, writer),
                        (native, '_poll_host_health', old_health, health),
                        (native.HostLiteLLMProcess, 'stop', old_stop, stop),
                        (native, 'shutil', old_shutil, _SnapshotShutil(old_shutil, self)),
                        (logging_module, '_exchange_metadata', old_metadata, parser.enrich_exchange_metadata(old_metadata))]
        applied = []
        try:
            for target, name, original, replacement in replacements:
                setattr(target, name, replacement)
                applied.append((target, name, original, replacement))
            native._skillopt_native_responses_parent = self
            self.originals = replacements
            self.log_owner = log_owner
            self._index()
        except BaseException:
            _restore_pairs(applied)
            if getattr(native, '_skillopt_native_responses_parent', None) is self:
                del native._skillopt_native_responses_parent
            self.originals = None
            raise
        return self

    def uninstall(self):
        require(self.originals is not None, 'not_installed')
        native = self.originals[0][0]
        changed = _restore_pairs(self.originals)
        self.originals = None
        if getattr(native, '_skillopt_native_responses_parent', None) is self:
            del native._skillopt_native_responses_parent
        else:
            changed.append('parent_marker')
        require(not changed, 'foreign_owner_not_overwritten')

    def terminal_gate(self):
        logs = self.log_owner
        log_gate = logs is not None and bool(logs.records) and not logs.errors and all(
            any(c['complete_final_logs'] for c in row['captures']) and not row.get('unresolved_credential_refs')
            for row in logs.records.values())
        return {'passed': log_gate and bool(self.records) and not self.errors and all(
            row['writer_returned'] and row['child_health_verified']
            and any(c['phase'] == 'immediately_before_native_rmtree' and c['proxy_process_exited'] for c in row['captures'])
            for row in self.records.values()), 'runtime_count': len(self.records), 'reviewed_native_log_retention_gate': log_gate,
            'errors': deepcopy(self.errors), 'environment171_grade_and_provider_success_not_validated_by_this_gate': True}
