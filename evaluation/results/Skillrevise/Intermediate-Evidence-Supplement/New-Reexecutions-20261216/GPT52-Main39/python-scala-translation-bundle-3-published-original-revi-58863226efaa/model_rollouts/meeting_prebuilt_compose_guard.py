"""Process-local compose override plus actual-container image identity gate."""
import json
import re
from pathlib import Path


def image_environment(env, image, expected, use_prebuilt):
    result = dict(env)
    if use_prebuilt and image in expected:
        # Task-provided compose files are loaded after the standard prebuilt
        # compose file and may reference MAIN_IMAGE_NAME instead of PREBUILT.
        result['MAIN_IMAGE_NAME'] = image
        result['PREBUILT_IMAGE_NAME'] = image
    return result


def install(manifest, sandbox_class=None, ensure_visual_api=False):
    expected = {item['image']: item['image_id'] for item in
                json.loads(Path(manifest).read_text())['tasks'].values()}
    if not expected or any(not value.startswith('sha256:') for value in expected.values()):
        raise RuntimeError('Exact expected image IDs required')
    if sandbox_class is None:
        from benchflow.sandbox.docker import DockerSandbox
        sandbox_class = DockerSandbox
    existing = getattr(sandbox_class, '_meeting_image_guard_targets', None)
    if existing is not None:
        if existing != expected or getattr(sandbox_class, '_meeting_image_guard_api', False) != ensure_visual_api:
            raise RuntimeError('Do not replace another image guard in the same process')
        return expected
    original_env = sandbox_class._docker_compose_env
    original_start = sandbox_class.start

    def env(self):
        return image_environment(original_env(self), self.task_env_config.docker_image,
                                 expected, self._use_prebuilt)

    async def start(self, force_build):
        await original_start(self, force_build)
        image = self.task_env_config.docker_image
        if not self._use_prebuilt or image not in expected:
            return
        listing = await self._run_docker_compose_command(['ps', '-q', 'main'], check=False)
        # Compose merges warnings about unset optional variables into stdout.
        # Its first line is not necessarily a container ID.
        ids = [line.strip() for line in (listing.stdout or '').splitlines()
               if re.fullmatch('[0-9a-f]{12,64}', line.strip())]
        if listing.return_code != 0 or len(ids) != 1:
            raise RuntimeError('Prebuilt identity gate: unique main container ID missing')
        container = ids[0]
        observed = await self._docker_cli(['inspect', '--format', '{{.Image}}', container])
        actual = (observed.stdout or '').strip()
        record = dict(requested_image=image, expected_image_id=expected[image],
                      actual_image_id=actual, container_id=container,
                      matches=actual == expected[image],
                      stage='after_sandbox_start_before_agent_install_and_model_calls')
        if self.rollout_paths is not None:
            output = self.rollout_paths.rollout_dir / 'actual_image_identity.json'
            output.write_text(json.dumps(record, indent=2) + '\n')
        if not record['matches']:
            raise RuntimeError('Prebuilt identity gate: actual main image differs from manifest')
        if ensure_visual_api:
            # The published Next config rewrites to localhost:4000. A compose
            # sidecar alone is not sufficient; start the original bundled API,
            # with its original fixture data and deliberate response delays.
            command = '''if ! curl -fsS --connect-timeout 2 --max-time 5 http://127.0.0.1:4000/api/results-bar >/dev/null 2>&1; then
test -f /api/package.json || exit 97
(cd /api && nohup npm start >/tmp/meeting-task-api.log 2>&1 </dev/null &)
fi
for attempt in 1 2 3 4 5 6 7 8 9 10 11 12 13 14 15; do
if curl -fsS --connect-timeout 2 --max-time 5 http://127.0.0.1:4000/api/results-bar >/dev/null 2>&1; then exit 0; fi
sleep 1
done
exit 97'''
            ready = await self.exec(command, timeout_sec=110)
            record['published_local_api_ready_before_model'] = ready.return_code == 0
            record['api_fixture_implementation_or_delays_modified'] = False
            if self.rollout_paths is not None:
                output.write_text(json.dumps(record, indent=2) + '\n')
            if ready.return_code:
                raise RuntimeError('Published localhost API fixture failed before model start')

    sandbox_class._docker_compose_env = env
    sandbox_class.start = start
    sandbox_class._meeting_image_guard_targets = expected
    sandbox_class._meeting_image_guard_api = ensure_visual_api
    return expected
