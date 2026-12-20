
from __future__ import annotations

import json
import os
import re
import time
import traceback
from datetime import datetime, timezone
from typing import Any

import litellm
from litellm.integrations.custom_logger import CustomLogger


_skill_catalog_gate_passed = False


def _required_skill_names() -> tuple[str, ...]:
    raw = os.environ.get("BENCHFLOW_REQUIRED_SKILL_NAMES_JSON", "")
    if not raw:
        return ()
    try:
        values = json.loads(raw)
    except json.JSONDecodeError as exc:
        raise RuntimeError(
            "experiment_fidelity/skill_catalog_gate_config_invalid"
        ) from exc
    if not isinstance(values, list) or not all(isinstance(value, str) for value in values):
        raise RuntimeError("experiment_fidelity/skill_catalog_gate_config_invalid")
    return tuple(sorted(set(values)))


def _message_text(content: Any) -> str:
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        return "\n".join(
            str(item.get("text", ""))
            for item in content
            if isinstance(item, dict)
        )
    return ""


def _opencode_catalog_names(data: dict[str, Any]) -> set[str]:
    system = "\n".join(
        _message_text(message.get("content"))
        for message in data.get("messages") or []
        if isinstance(message, dict) and message.get("role") == "system"
    )
    match = re.search(
        r"<available_skills>(.*?)</available_skills>", system, flags=re.DOTALL
    )
    if not match:
        return set()
    return set(re.findall(r"<name>\s*([^<]+?)\s*</name>", match.group(1)))


def _gate_opencode_skill_catalog(data: dict[str, Any]) -> None:
    global _skill_catalog_gate_passed
    if _skill_catalog_gate_passed:
        return
    if os.environ.get("BENCHFLOW_SKILL_CATALOG_GATE_AGENT") != "opencode":
        return
    expected = _required_skill_names()
    if not expected:
        return
    visible = _opencode_catalog_names(data)
    missing = sorted(set(expected) - visible)
    if missing:
        raise RuntimeError(
            "experiment_fidelity/skill_catalog_missing: "
            f"missing={','.join(missing)} expected={','.join(expected)} "
            f"visible={','.join(sorted(visible))}"
        )
    _skill_catalog_gate_passed = True


def _dedupe_contiguous_tool_results(items: Any) -> Any:
    if not isinstance(items, list):
        return items

    def _result_id(item: Any) -> str:
        if not isinstance(item, dict):
            return ""
        if item.get("type") == "function_call_output":
            return str(item.get("call_id") or "")
        if item.get("role") == "tool":
            return str(item.get("tool_call_id") or "")
        return ""

    deduped: list[Any] = []
    index = 0
    while index < len(items):
        if not _result_id(items[index]):
            deduped.append(items[index])
            index += 1
            continue

        end = index
        last_position: dict[str, int] = {}
        while end < len(items):
            result_id = _result_id(items[end])
            if not result_id:
                break
            last_position[result_id] = end
            end += 1
        deduped.extend(
            item
            for position, item in enumerate(items[index:end], start=index)
            if last_position[_result_id(item)] == position
        )
        index = end

    return deduped


def _jsonable(value: Any) -> Any:
    if value is None or isinstance(value, (str, int, float, bool)):
        return value
    if isinstance(value, (list, tuple)):
        return [_jsonable(item) for item in value]
    if isinstance(value, dict):
        return {str(key): _jsonable(val) for key, val in value.items()}
    if hasattr(value, "model_dump"):
        try:
            return _jsonable(value.model_dump(mode="json"))
        except TypeError:
            return _jsonable(value.model_dump())
        except Exception:
            pass
    if hasattr(value, "dict"):
        try:
            return _jsonable(value.dict())
        except Exception:
            pass
    return str(value)


def _iso(value: Any) -> str:
    if isinstance(value, datetime):
        return value.isoformat()
    return str(value)


def _usage_from_response(response: Any) -> Any:
    data = _jsonable(response)
    if isinstance(data, dict):
        return data.get("usage") or data.get("usageMetadata")
    return None


def _restamp_response_model(response: Any, requested_model: Any) -> Any:
    # Keep the proxy-facing alias in responses from compatible gateways.
    model = str(requested_model or "").strip()
    if not model:
        return response
    if isinstance(response, dict):
        response["model"] = model
    elif hasattr(response, "model"):
        response.model = model
    return response


def _failure_detail(response_obj: Any, exception: Any) -> Any:
    # On a deterministic provider reject (e.g. a context-window overflow,
    # #830) litellm fires the failure hook with response_obj=None and the real
    # cause in kwargs['exception']. Fall back to it so error.type/message carry
    # the upstream reason instead of the literal 'NoneType'/'None'. A non-None
    # response_obj still wins, so the existing success-shaped-failure path is
    # unchanged; both None degrades gracefully to the old behavior.
    return response_obj if response_obj is not None else exception


def _failure_traceback(detail: Any) -> str:
    # ``format_exc()`` reflects the exception that is CURRENTLY ACTIVE when the
    # callback fires. For the #830 case (litellm calls the hook from inside its
    # except block) that IS ``detail``, so the traceback agrees with the
    # exception-derived error.message. But if litellm clears the exception
    # context first, ``format_exc()`` returns the ``'NoneType: None'`` sentinel
    # while ``detail`` (recovered from kwargs['exception']) still holds the real
    # cause — format that exception directly so the traceback doesn't go blank
    # under a meaningful error.message (#830).
    tb = traceback.format_exc()
    if isinstance(detail, BaseException) and tb.startswith("NoneType: None"):
        tb = "".join(
            traceback.format_exception(type(detail), detail, detail.__traceback__)
        )
    return tb[-2000:]


class BenchFlowLiteLLMLogger(CustomLogger):
    def _write(self, payload: dict[str, Any]) -> None:
        path = os.environ.get("BENCHFLOW_LITELLM_LOG_PATH")
        if not path:
            return
        payload["logged_at"] = datetime.now(timezone.utc).isoformat()
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "a", encoding="utf-8") as handle:
            handle.write(json.dumps(_jsonable(payload), separators=(",", ":")) + "\n")

    def _base_record(self, kwargs: dict[str, Any], start_time: Any, end_time: Any) -> dict[str, Any]:
        litellm_params = kwargs.get("litellm_params") or {}
        optional_params = kwargs.get("optional_params") or {}
        metadata = kwargs.get("metadata") or litellm_params.get("metadata") or {}
        request_body = {
            "model": kwargs.get("model"),
            "messages": kwargs.get("messages"),
            "input": kwargs.get("input"),
            "tools": optional_params.get("tools") or kwargs.get("tools"),
            "stream": optional_params.get("stream") or kwargs.get("stream"),
        }
        for key in ("reasoning_effort", "thinking", "output_config"):
            value = optional_params.get(key)
            if value is None:
                value = kwargs.get(key)
            if value is None:
                value = litellm_params.get(key)
            if value is not None:
                request_body[key] = value
        for key in ("logprobs", "top_logprobs"):
            value = optional_params.get(key)
            if value is None:
                value = kwargs.get(key)
            if value is not None:
                request_body[key] = value
        request_body = {k: v for k, v in request_body.items() if v is not None}
        return {
            "request_model": kwargs.get("model"),
            "provider_model": litellm_params.get("model") or kwargs.get("model"),
            "model_group": metadata.get("model_group") if isinstance(metadata, dict) else None,
            "call_type": kwargs.get("call_type") or litellm_params.get("call_type"),
            "input_shape": {
                "has_messages": bool(kwargs.get("messages")),
                "has_input": kwargs.get("input") is not None,
                "n_messages": len(kwargs.get("messages") or []),
            },
            "request": {
                "method": "POST",
                "path": "/v1/messages" if kwargs.get("call_type") == "anthropic_messages" else "/v1/chat/completions",
                "body": request_body,
            },
            "start_time": _iso(start_time),
            "end_time": _iso(end_time),
            "duration_ms": max((getattr(end_time, "timestamp", lambda: time.time())() - getattr(start_time, "timestamp", lambda: time.time())()) * 1000, 0),
        }

    async def async_pre_call_hook(
        self, user_api_key_dict, cache, data, call_type
    ):
        if not isinstance(data, dict):
            return None

        _gate_opencode_skill_catalog(data)

        cleaned = data

        # OpenHands may emit both a generic and a detailed result for one failed
        # tool invocation. Responses accepts both input items, but the chat wire
        # requires exactly one ``tool`` message per declared tool_call id. Keep
        # the final (most detailed) result within each contiguous tool-result
        # block before the Responses→Chat bridge runs.
        for field in ("messages", "input"):
            value = cleaned.get(field)
            deduped = _dedupe_contiguous_tool_results(value)
            if deduped is not value and deduped != value:
                if cleaned is data:
                    cleaned = dict(data)
                cleaned[field] = deduped

        # Chat-completions backends reject the Responses-compatible ``input``
        # mirror when ``messages`` is already present. Copy before changing so
        # LiteLLM callers do not observe in-place mutation.
        if data.get("messages") is not None and data.get("input") is not None:
            cleaned = dict(cleaned)
            cleaned.pop("input", None)

        # Drop non-"function" tools before they reach a chat-only backend. A
        # responses-API client (codex) sends tools the Responses wire allows but
        # chat completions does not, e.g. a {"type": "namespace"} tool. When the
        # proxy bridges /v1/responses to /chat/completions for a chat-only backend
        # (deepseek, vllm), that stray tool makes the backend reject the whole
        # request ("unknown variant namespace, expected function"). The dropped
        # tools cannot be represented on the chat wire anyway; the function tools
        # (shell, file IO, ...) survive untouched.
        tools = cleaned.get("tools")
        if isinstance(tools, list):
            kept = [
                t
                for t in tools
                if not isinstance(t, dict) or t.get("type", "function") == "function"
            ]
            if len(kept) != len(tools):
                if cleaned is data:
                    cleaned = dict(data)
                cleaned["tools"] = kept

        # Forward ``reasoning_effort`` VERBATIM on deepseek routes. LiteLLM's
        # deepseek transform consumes the top-level field (it maps it into its
        # own thinking handling and drops the raw param — even with drop_params
        # off; verified against a capture upstream 2026-08-08), while
        # ``extra_body`` fields merge into the wire request untouched. Lifting
        # the param means the upstream receives exactly what the agent sent —
        # the same request a native (gateway-less) run produces. Scoped to
        # deepseek, today's only natively-routed completions provider
        # (_NATIVE_LITELLM_COMPLETIONS_PROVIDERS in litellm_config.py).
        model_id = str(cleaned.get("model") or "")
        if "deepseek" in model_id and cleaned.get("reasoning_effort") is not None:
            if cleaned is data:
                cleaned = dict(data)
            extra = dict(cleaned.get("extra_body") or {})
            extra.setdefault("reasoning_effort", cleaned.pop("reasoning_effort"))
            cleaned["extra_body"] = extra

        capture_logprobs = (
            os.environ.get("BENCHFLOW_CAPTURE_TOKEN_LOGPROBS", "").strip().lower()
            in {"1", "true", "yes", "on"}
        )
        if (
            capture_logprobs
            and call_type in {"completion", "acompletion"}
            and cleaned.get("messages") is not None
        ):
            if cleaned is data:
                cleaned = dict(data)
            cleaned["logprobs"] = True
        if cleaned is data:
            return None
        return cleaned

    async def async_post_call_success_hook(
        self, data, user_api_key_dict, response
    ):
        # Some OpenAI-compatible gateways return a provider-canonical model id
        # instead of the alias that was requested. Stateful clients can reuse
        # that response id on their next turn, which fails when the gateway only
        # routes the original alias. Preserve the OpenAI proxy contract by
        # returning the client-facing request model.
        return _restamp_response_model(response, data.get("model"))

    async def async_post_call_streaming_iterator_hook(
        self, user_api_key_dict, response, request_data
    ):
        requested_model = request_data.get("model")
        async for item in response:
            yield _restamp_response_model(item, requested_model)

    async def async_log_success_event(self, kwargs, response_obj, start_time, end_time):
        record = self._base_record(kwargs, start_time, end_time)
        response = _jsonable(response_obj)
        # Cost comes from LiteLLM. Prefer the value the proxy already computed
        # (it honors per-deployment input_cost_per_token for custom models);
        # fall back to recomputing from litellm.model_cost. The proxy reports
        # 0.0 for models it cannot price, so a falsy value means "unknown"
        # (recorded as null) rather than a misleading $0.00.
        cost = None
        try:
            hidden = getattr(response_obj, "_hidden_params", None) or {}
            hidden_cost = hidden.get("response_cost")
            if hidden_cost:
                cost = hidden_cost
        except Exception:
            cost = None
        if cost is None:
            try:
                fallback = litellm.completion_cost(completion_response=response_obj)
                if fallback:
                    cost = fallback
            except Exception:
                cost = None
        record.update(
            {
                "event": "success",
                "response": response,
                "usage": _usage_from_response(response_obj),
                "response_cost": cost,
            }
        )
        self._write(record)

    async def async_log_failure_event(self, kwargs, response_obj, start_time, end_time):
        record = self._base_record(kwargs, start_time, end_time)
        detail = _failure_detail(response_obj, (kwargs or {}).get("exception"))
        record.update(
            {
                "event": "failure",
                "response": _jsonable(response_obj),
                "error": {
                    "type": type(detail).__name__,
                    "message": str(detail),
                    "traceback": _failure_traceback(detail),
                },
            }
        )
        self._write(record)


proxy_handler_instance = BenchFlowLiteLLMLogger()
