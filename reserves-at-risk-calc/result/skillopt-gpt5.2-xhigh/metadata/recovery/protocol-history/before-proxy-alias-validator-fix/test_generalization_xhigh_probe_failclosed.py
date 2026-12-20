"""Guards stale successful native provider preflight during reserve recovery.

Runs the actual controller probe with temporary BATCH, fake native process and
HTTPX MockTransport. All socket connects and .env reads are forbidden.
"""

import asyncio
from contextlib import ExitStack
from copy import deepcopy
import importlib.util
import json
from pathlib import Path
import socket
import sys
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest
from unittest.mock import patch

import httpx

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "skill-repair-benchmark/src"))
from benchflow.providers import litellm_runtime, litellm_config  # noqa: E402 - checkout path above

USAGE = {"prompt_tokens": 2, "completion_tokens": 1, "total_tokens": 3}
CHAT = {
    "model": "gpt-5.2-2025-12-11",
    "choices": [{"message": {"content": "OK"}, "finish_reason": "stop"}],
    "usage": USAGE,
}
RESPONSES = {
    "model": "gpt-5.2-2025-12-11",
    "output": [{"type": "message", "content": [{"type": "output_text", "text": "OK"}]}],
    "usage": {"input_tokens": 2, "output_tokens": 1, "total_tokens": 3},
}


def exchange():
    return {
        "request": {"body": {"model": "gpt-5.2", "reasoning_effort": "xhigh"}},
        "response": {"status_code": 200, "body": deepcopy(CHAT)},
    }


class ProbeFailclosedTests(unittest.IsolatedAsyncioTestCase):
    @classmethod
    def setUpClass(cls):
        spec = importlib.util.spec_from_file_location(
            "independent_probe_review", ROOT / "scripts/run_generalization_xhigh.py"
        )
        cls.controller = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(cls.controller)

    def setUp(self):
        self.temp = TemporaryDirectory()
        self.batch = Path(self.temp.name) / "batch"
        self.batch.mkdir()
        self.stack = ExitStack()
        self.connects = []

        def deny(*args, **kwargs):
            self.connects.append(True)
            raise AssertionError("No real network")

        self.stack.enter_context(patch.object(socket.socket, "connect", deny))
        self.stack.enter_context(patch.object(socket.socket, "connect_ex", deny))
        original_read = Path.read_text

        def no_env_read(path, *args, **kwargs):
            if path.name == ".env":
                raise AssertionError(".env must not be read")
            return original_read(path, *args, **kwargs)

        self.stack.enter_context(patch.object(Path, "read_text", no_env_read))
        self.stack.enter_context(patch.object(self.controller, "BATCH", self.batch))
        self.stack.enter_context(
            patch.object(
                self.controller, "configure_env", return_value={"synthetic": True}
            )
        )
        self.stack.enter_context(
            patch.object(
                self.controller, "apply_gpt52_gateway_timeout", return_value=None
            )
        )
        self.route = SimpleNamespace(
            requested_model="ai360/gpt-5.2",
            provider_name="ai360",
            model_alias="synthetic-route",
        )
        self.stack.enter_context(
            patch.object(
                litellm_config, "resolve_litellm_route", return_value=self.route
            )
        )
        self.responses = [deepcopy(CHAT), deepcopy(RESPONSES)]
        self.statuses = [200, 200]
        self.exchanges = [exchange(), exchange()]
        self.start_error = self.stop_error = self.uninstall_error = (
            self.request_error
        ) = None
        self.retained = True
        self.sent = []
        self.purposes = []
        self.stopped = False
        case = self

        class Proxy:
            endpoint = SimpleNamespace(local_base_url="http://127.0.0.1:12345")
            trajectory = None

            async def stop(self):
                case.stopped = True
                self.trajectory = SimpleNamespace(
                    model_dump=lambda **kwargs: {"exchanges": case.exchanges}
                )
                if case.stop_error is not None:
                    raise case.stop_error

        self.proxy = Proxy()

        async def start(**kwargs):
            if self.start_error is not None:
                raise self.start_error
            return self.proxy

        self.stack.enter_context(
            patch.object(litellm_runtime, "_start_host_litellm", start)
        )

        def observer(directory, purpose):
            self.purposes.append(purpose)
            self.controller.write_json(
                directory / "gateway-logs/GATEWAY_LOG_RETENTION.json",
                {
                    "artifact_retention_gate": self.retained,
                    "installation_purpose": purpose,
                },
            )

            class Observer:
                records = {"synthetic": {"secrets": {"synthetic-provider-secret"}}}

                def uninstall(self):
                    if case.uninstall_error is not None:
                        raise case.uninstall_error

            return Observer()

        self.stack.enter_context(
            patch.object(self.controller, "log_observer", observer)
        )
        realclient = httpx.AsyncClient

        async def dispatch(request):
            if self.request_error is not None:
                raise self.request_error
            self.sent.append(
                {"path": request.url.path, "body": json.loads(request.content)}
            )
            index = len(self.sent) - 1
            return httpx.Response(
                self.statuses[index], request=request, json=self.responses[index]
            )

        def client(*args, **kwargs):
            self.assertEqual(kwargs["trust_env"], False)
            self.assertEqual(kwargs["timeout"], 180)
            return realclient(*args, transport=httpx.MockTransport(dispatch), **kwargs)

        self.stack.enter_context(patch.object(httpx, "AsyncClient", client))
        self.seed_old_success()

    def tearDown(self):
        self.stack.close()
        self.assertEqual(self.connects, [])
        self.temp.cleanup()

    def seed_old_success(self):
        self.controller.write_json(
            self.batch / "PROVIDER_PREFLIGHT.json",
            {"passed": True, "stale_old_route": True},
        )

    def latest(self):
        return json.loads((self.batch / "PROVIDER_PREFLIGHT.json").read_text())

    async def rejected(self):
        with self.assertRaises(BaseException) as caught:
            await self.controller.probe()
        self.assertIs(self.latest()["passed"], False)
        self.assertNotIn("stale_old_route", self.latest())
        return caught.exception

    async def test_success_requires_actual_dual_callbacks_and_unchanged_request_bodies(
        self,
    ):
        await self.controller.probe()
        report = self.latest()
        self.assertTrue(report["passed"])
        self.assertTrue(report["actual_trajectory_gate"])
        self.assertTrue(self.stopped)
        self.assertEqual(self.purposes, ["provider-diagnostic"])
        self.assertEqual(
            self.sent,
            [
                {
                    "path": "/v1/chat/completions",
                    "body": {
                        "model": "synthetic-route",
                        "reasoning_effort": "xhigh",
                        "max_completion_tokens": 128,
                        "messages": [{"role": "user", "content": "Reply only OK."}],
                    },
                },
                {
                    "path": "/v1/responses",
                    "body": {
                        "model": "synthetic-route-responses-bridge",
                        "reasoning": {"effort": "xhigh"},
                        "max_output_tokens": 128,
                        "input": [{"role": "user", "content": "Reply only OK."}],
                    },
                },
            ],
        )

    async def test_configure_failure_overwrites_stale_success_before_setup(self):
        error = RuntimeError("synthetic runtime SHA mismatch")
        with patch.object(self.controller, "configure_env", side_effect=error):
            self.assertIs(await self.rejected(), error)

    async def test_observer_setup_failure_overwrites_stale_success(self):
        error = KeyError("synthetic helper key")
        with patch.object(self.controller, "log_observer", side_effect=error):
            self.assertIs(await self.rejected(), error)

    async def test_native_start_failure_overwrites_stale_success(self):
        self.start_error = RuntimeError("synthetic proxy startup")
        self.assertIs(await self.rejected(), self.start_error)

    async def test_native_stop_failure_overwrites_stale_success(self):
        self.stop_error = RuntimeError("synthetic stop")
        self.assertIs(await self.rejected(), self.stop_error)

    async def test_uninstall_failure_overwrites_stale_success(self):
        self.uninstall_error = RuntimeError("synthetic uninstall")
        self.assertIs(await self.rejected(), self.uninstall_error)

    async def test_original_request_error_not_masked_by_cleanup_error(self):
        self.request_error = ValueError("synthetic request")
        self.stop_error = RuntimeError("synthetic stop")
        self.assertIs(await self.rejected(), self.request_error)
        self.assertEqual(
            [e["phase"] for e in self.latest()["errors"]],
            ["setup_or_requests", "gateway_stop"],
        )

    async def test_callback_wrong_effort_status_request_model_or_response_model_rejected(
        self,
    ):
        for field in ["effort", "status", "request_model", "response_model"]:
            with self.subTest(field=field):
                self.seed_old_success()
                self.sent = []
                self.exchanges = [exchange(), exchange()]
                row = self.exchanges[1]
                if field == "effort":
                    row["request"]["body"]["reasoning_effort"] = "high"
                elif field == "status":
                    row["response"]["status_code"] = 500
                elif field == "request_model":
                    row["request"]["body"]["model"] = "gpt-other"
                else:
                    row["response"]["body"]["model"] = "gpt-other"
                await self.rejected()
                self.assertFalse(self.latest()["actual_trajectory_gate"])

    async def test_usage_only_length_and_reasoning_output_do_not_pass(self):
        self.responses[0]["choices"][0]["message"]["content"] = None
        self.responses[0]["choices"][0]["finish_reason"] = "length"
        self.responses[1]["output"] = [
            {"type": "reasoning", "summary": [{"text": "hidden-only"}]}
        ]
        await self.rejected()
        self.assertFalse(self.latest()["functional_reply_gate"])

    async def test_actual_callback_usage_only_length_does_not_pass(self):
        self.exchanges[1]["response"]["body"]["choices"][0]["message"]["content"] = None
        self.exchanges[1]["response"]["body"]["choices"][0]["finish_reason"] = "length"
        await self.rejected()
        self.assertFalse(self.latest()["actual_trajectory_gate"])

    async def test_unrequested_tool_objects_without_text_do_not_pass_reply_ok_probe(self):
        malformed = {'function': {'name': 'unrequested'}}
        self.responses[0]['choices'][0]['message'].update(content=None, tool_calls=[malformed])
        self.responses[1]['output'] = [{'type': 'function_call', 'name': 'unrequested'}]
        for row in self.exchanges:
            row['response']['body']['choices'][0]['message'].update(content=None, tool_calls=[malformed])
        await self.rejected()
        self.assertFalse(self.latest()['functional_reply_gate'])
        self.assertFalse(self.latest()['actual_trajectory_gate'])

    async def test_zero_partial_or_negative_usage_rejected(self):
        for usage in [
            {"total_tokens": 0},
            {"prompt_tokens": 0, "completion_tokens": 0, "total_tokens": 0},
            {"prompt_tokens": 2, "completion_tokens": -1, "total_tokens": 1},
        ]:
            with self.subTest(usage=usage):
                self.seed_old_success()
                self.sent = []
                self.exchanges = [exchange(), exchange()]
                self.exchanges[0]["response"]["body"]["usage"] = usage
                await self.rejected()
                self.assertFalse(self.latest()["actual_trajectory_gate"])

    async def test_frontend_zero_usage_or_wrong_model_rejected(self):
        for field in ["zero_usage", "wrong_model"]:
            with self.subTest(field=field):
                self.seed_old_success()
                self.sent = []
                self.responses = [deepcopy(CHAT), deepcopy(RESPONSES)]
                if field == "zero_usage":
                    self.responses[0]["usage"] = {"total_tokens": 0}
                else:
                    self.responses[0]["model"] = "other-model"
                await self.rejected()
                self.assertFalse(self.latest()["functional_reply_gate"])

    async def test_malformed_actual_callback_reports_false_instead_of_stale_true(self):
        self.exchanges = [{"response": {}}, exchange()]
        self.assertIsInstance(await self.rejected(), KeyError)
        self.assertEqual(
            self.latest()["errors"][0]["phase"], "gateway_evidence_validation"
        )

    async def test_cancelled_start_reports_false_and_preserves_cancellation(self):
        self.start_error = asyncio.CancelledError()
        self.assertIs(await self.rejected(), self.start_error)

    async def test_missing_log_gate_rejects(self):
        self.retained = False
        await self.rejected()
        self.assertFalse(self.latest()["gateway_logs_retained"])

    async def test_per_probe_report_write_failure_preserves_false_latest(self):
        original = self.controller.write_json
        error = OSError("synthetic perprobe write")

        def write(path, value):
            if path.name == "PROVIDER_PREFLIGHT.json" and path.parent != self.batch:
                raise error
            return original(path, value)

        with patch.object(self.controller, "write_json", write):
            self.assertIs(await self.rejected(), error)

    async def test_final_latest_write_failure_still_leaves_entry_false(self):
        original = self.controller.write_json
        calls = 0
        error = OSError("synthetic final write")

        def write(path, value):
            nonlocal calls
            if path == self.batch / "PROVIDER_PREFLIGHT.json":
                calls += 1
                if calls == 2:
                    raise error
            return original(path, value)

        with patch.object(self.controller, "write_json", write):
            self.assertIs(await self.rejected(), error)
