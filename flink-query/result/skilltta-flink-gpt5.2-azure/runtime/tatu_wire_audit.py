"""Apply and attest the declared effort on the Tatu Chat Completions wire."""
import hashlib
import json
import os
from datetime import datetime, timezone

import httpx


def merge_tool_outputs(payload):
    """Combine adjacent tool results for one call while retaining their content."""
    messages = []
    tool_results = {}
    merged = 0
    for entry in payload["messages"]:
        if entry.get("role") != "tool":
            tool_results.clear()
            messages.append(entry)
            continue
        call_id = entry["tool_call_id"]
        previous = tool_results.get(call_id)
        if previous is None:
            tool_results[call_id] = entry
            messages.append(entry)
            continue
        first, second = previous["content"], entry["content"]
        if isinstance(first, str) and isinstance(second, str):
            previous["content"] = first + "\n\n" + second
        else:
            first = [{"type": "text", "text": first}] if isinstance(first, str) else first
            second = [{"type": "text", "text": second}] if isinstance(second, str) else second
            previous["content"] = first + second
        merged += 1
    payload["messages"] = messages
    return merged


def install():
    destination = os.environ.get("SKILLTTA_WIRE_AUDIT")
    if not destination:
        return

    original = httpx.AsyncClient._send_single_request

    async def send(client, request):
        if (
            request.url.host != "maas.tatucloud.com"
            or request.url.path != "/deployer/coding_tatu/v1/chat/completions"
        ):
            return await original(client, request)

        body = await request.aread()
        payload = json.loads(body)
        if payload.get("model") != "gpt-5.2@AZUREOPENAI-default":
            raise RuntimeError("Unexpected Tatu model in SkillTTA rollout")
        configured_effort = os.environ["SKILLTTA_REASONING_EFFORT"]
        incoming_effort = payload.get("reasoning_effort")
        merged_tool_messages = merge_tool_outputs(payload)
        if incoming_effort != configured_effort or merged_tool_messages:
            payload["reasoning_effort"] = configured_effort
            body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        headers = request.headers.copy()
        headers["content-length"] = str(len(body))
        headers["connection"] = "close"
        extensions = dict(request.extensions)
        timeouts = dict(extensions.get("timeout") or {})
        read_timeout = timeouts.get("read")
        timeouts["read"] = min(900.0, read_timeout) if read_timeout is not None else 900.0
        extensions["timeout"] = timeouts
        request = httpx.Request(
            request.method,
            request.url,
            headers=headers,
            content=body,
            extensions=extensions,
        )
        evidence = {
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "endpoint": str(request.url.copy_with(query=None)),
            "model": payload.get("model"),
            "reasoning_effort": payload["reasoning_effort"],
            "reasoning_effort_before_transport": incoming_effort,
            "merged_tool_messages": merged_tool_messages,
            "http_read_timeout_sec": timeouts["read"],
            "body_sha256": hashlib.sha256(body).hexdigest(),
        }
        with open(destination.removesuffix(".jsonl") + ".started.jsonl", "a", encoding="utf-8") as stream:
            stream.write(json.dumps(evidence) + "\n")
        try:
            response = await original(client, request)
            evidence["status_code"] = response.status_code
            return response
        except Exception as exc:
            evidence["error_type"] = type(exc).__name__
            raise
        finally:
            with open(destination, "a", encoding="utf-8") as stream:
                stream.write(json.dumps(evidence) + "\n")

    httpx.AsyncClient._send_single_request = send
