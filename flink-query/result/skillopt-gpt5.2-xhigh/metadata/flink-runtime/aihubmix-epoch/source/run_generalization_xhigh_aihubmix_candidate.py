"""Unadopted Flink-only AIHUBMIX SSE formal-controller source candidate.

Training selection remains the disclosed historical high run. Native scoring,
agent/network policy, 60-iteration budget and native hardening are unchanged.
"""
from __future__ import annotations

import argparse
import asyncio
import fcntl
import hashlib
import importlib.util
import json
import math
import os
from pathlib import Path
import shlex
import shutil
import subprocess
import sys
import time
import uuid
from datetime import datetime, timezone

ROOT = Path(__file__).resolve().parents[6]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "skill-repair-benchmark/src"))
from adapters.common.executor_api import new_executor
from scripts.jpg_repair_runtime import write_json, safe_exception
from scripts.generalization_resources import ResourceRecorder, command, resource_gates_passed
from scripts.run_generalization_pipeline import configure_env as _base_configure_env, skill_hash
from scripts.patch_generalization_runtime import patch
from scripts.tatu_network import apply_tatu_proxy
from scripts.gpt52_gateway_timeout import apply_gpt52_gateway_timeout, TIMEOUT_SECONDS
from scripts.gpt52_gateway_connection_policy import install_gpt52_gateway_connection_policy
from scripts.gateway_log_retention_candidate import GatewayLogRetention, redact
from scripts.gpt52_frozen_agent_install import FrozenAgentInstall

OLD = ROOT / "experiments/gpt52-generalization-20261211"
BATCH = ROOT / "experiments/gpt52-generalization-xhigh-20261219"
SOURCE = ROOT / "generalization-source"
PYTHON = ROOT / "skill-repair-benchmark/.venv/bin/python"
TASKS = {"reserves-at-risk-calc": ("group_01", "group_02", "group_03"),
         "flink-query": ("scale", "stages", "combined")}
_FROZEN_AGENT_INSTALL = None
SOURCE_FILES = {
    "controller_sha256": Path(__file__).resolve().relative_to(ROOT).as_posix(),
    "sse_parent_sha256": 'experiments/gpt52-generalization-xhigh-20261219/startup_checks/flink-scale-r03-provider-fault-preparation/fresh-uv-a06-long-wait-fault-preparation/aihubmix-native-diagnostic-candidate/sse_parent.py',
    "sse_child_sha256": 'experiments/gpt52-generalization-xhigh-20261219/startup_checks/flink-scale-r03-provider-fault-preparation/fresh-uv-a06-long-wait-fault-preparation/aihubmix-native-diagnostic-candidate/sse_child.py',
    "backend_route_helper_sha256": 'experiments/gpt52-generalization-xhigh-20261219/startup_checks/flink-scale-r03-provider-fault-preparation/fresh-uv-a06-long-wait-fault-preparation/aihubmix-native-diagnostic-candidate/route.py',
    "resource_collector_sha256": "scripts/generalization_resources.py",
    "runtime_check_script_sha256": "scripts/check_generalization_xhigh_runtime.py",
    "network_helper_sha256": "scripts/tatu_network.py",
    "gateway_timeout_helper_sha256": "scripts/gpt52_gateway_timeout.py",
    "gateway_log_retention_helper_sha256": "scripts/gateway_log_retention_candidate.py",
    "gateway_connection_policy_helper_sha256": "scripts/gpt52_gateway_connection_policy.py",
}

AIHUB_DIRECTORY = ROOT / 'experiments/gpt52-generalization-xhigh-20261219/startup_checks/flink-scale-r03-provider-fault-preparation/fresh-uv-a06-long-wait-fault-preparation/aihubmix-native-diagnostic-candidate'
AIHUB_FORMAL_DIRECTORY = Path(__file__).resolve().parent
AIHUB_BASE_URL = "https://maas.tatucloud.com/deployer/AIHUBMIX-default/v1"
AIHUB_COMPONENT_SHA256 = {'route.py': '17828b791629aaa16bae870dd44d30b679d795a90b1af9fb1a93be4513d752ad', 'prebody_child.py': '9814765bef6bc092be9f9621acf322831257eecfb7529ba7f9532bc665ba2746', 'prebody_parent.py': '4c39ff5a2333a3f05455f7c3b5e763366522b135b774997fad533d9a3b5bf9e8', 'sse_child.py': '3cc0f2f2007fcdd8d7f2ab977c7b153fc61b48254f06fea17453e7b6c701efe1', 'sse_parent.py': 'f7b147f2643f0d7565336169a54277bafbb5cad098ebdfb729641feef0fedb49'}
AIHUB_SHORT_EVIDENCE = {'profile': 'short', 'result_file': '<WORKSPACE>/experiments/gpt52-generalization-xhigh-20261219/provider_probes/native-aihubmix-sse-short-8c0a392b0d43/RESULT.json', 'result_sha256': 'f5c3363d3934ca5ef84e0c0c5a57d5cc6d4a52b879d629c5b16736a38a46e35d', 'review_file': '<WORKSPACE>/experiments/gpt52-generalization-xhigh-20261219/startup_checks/flink-scale-r03-provider-fault-preparation/fresh-uv-a06-long-wait-fault-preparation/aihubmix-native-diagnostic-candidate/actual-short01-independent-review/INDEPENDENT_ACTUAL_SHORT_REVIEW.json', 'review_sha256': '05e48ccd18ed1c9fb539fecef2295a6644e65936d4c7a3a5c553cd3f6cf9b189', 'source_ledger_file': '<WORKSPACE>/experiments/gpt52-generalization-xhigh-20261219/startup_checks/flink-scale-r03-provider-fault-preparation/fresh-uv-a06-long-wait-fault-preparation/aihubmix-native-diagnostic-candidate/actual-short01-independent-review/ACTUAL_SOURCE_HASHES.json', 'source_ledger_sha256': 'c70b8be52c8885ffbaea15acd71795a35e2fcb1c87cc30d6900644136a42486f', 'profile_sha256': '9015cbb46377b8942e68562a1575df0f99ff6f857b8b7f744e5682ba1be7513b', 'execution_driver_sha256': '5b1f09355cc7b7c02aa3b98ed76fc433cf858ed627eae2d19408ef95518ab205', 'root_adoption_file': '<WORKSPACE>/experiments/gpt52-generalization-xhigh-20261219/startup_checks/flink-scale-r03-provider-fault-preparation/fresh-uv-a06-long-wait-fault-preparation/aihubmix-native-diagnostic-candidate/root-short01-approval/ROOT_ACTUAL_SHORT_EVIDENCE_ADOPTION.json', 'root_adoption_sha256': '377447e7cc4e3cbecd2710eabf56872fd2e1a76615081e217e3d9bc9fc1640ac'}
AIHUB_LONG_EVIDENCE = {'profile': 'long', 'result_file': '<WORKSPACE>/experiments/gpt52-generalization-xhigh-20261219/provider_probes/native-aihubmix-sse-long-c3a69ac05dd7/RESULT.json', 'result_sha256': '40f6e50b26707aadea88a48759f75c8d13de0a5d85abdbfb3bbe9bc451927cce', 'review_file': '<WORKSPACE>/experiments/gpt52-generalization-xhigh-20261219/startup_checks/flink-scale-r03-provider-fault-preparation/fresh-uv-a06-long-wait-fault-preparation/aihubmix-native-diagnostic-candidate/actual-long01-independent-review/INDEPENDENT_ACTUAL_LONG_REVIEW.json', 'review_sha256': '7fef51faf0c8fc294012bebbaa82caecb403bac290dc2be9fe1cbe5c03da5011', 'source_ledger_file': '<WORKSPACE>/experiments/gpt52-generalization-xhigh-20261219/startup_checks/flink-scale-r03-provider-fault-preparation/fresh-uv-a06-long-wait-fault-preparation/aihubmix-native-diagnostic-candidate/actual-long01-independent-review/ACTUAL_SOURCE_HASHES.json', 'source_ledger_sha256': '7266b0fac73be9c8c836652daa8d347f1b5d83f4e9ab241d197a868792867a0c', 'profile_sha256': '949926ad288a33975339a8398d62887a11702baacf87e40f09215f722da747f3', 'execution_driver_sha256': '5b1f09355cc7b7c02aa3b98ed76fc433cf858ed627eae2d19408ef95518ab205', 'root_adoption_file': '<WORKSPACE>/experiments/gpt52-generalization-xhigh-20261219/startup_checks/flink-scale-r03-provider-fault-preparation/fresh-uv-a06-long-wait-fault-preparation/aihubmix-native-diagnostic-candidate/root-long01-approval/ROOT_ACTUAL_LONG_EVIDENCE_ADOPTION.json', 'root_adoption_sha256': 'b9be105a280377522b34908cfd89010736e74a563f0b3d5c280648f7ec8c6f62'}
DIAGNOSTIC_IDENTITY = {'execution_utility_controller_sha256': '185cfeab833cf88bef283e892445d90df9ca68ce8b6d05285ce6cc0a22b4050f', 'execution_driver_sha256': '5b1f09355cc7b7c02aa3b98ed76fc433cf858ed627eae2d19408ef95518ab205', 'source_scientific_plan_sha256': 'def4d416eea75598d8a27710a0248235401538ab4de996d54b91941ed5cc360f', 'validation_controller_sha256': '2e7439fbdcbf18a7c9589550f561b77e16c8666afe045b645ba35b5c4661a217'}
AIHUB_DIAGNOSTIC_EXECUTION_SOURCES = {'experiments/gpt52-generalization-xhigh-20261219/startup_checks/flink-scale-r03-provider-fault-preparation/fresh-uv-a06-long-wait-fault-preparation/aihubmix-native-diagnostic-candidate/probe_native_aihubmix_sse_candidate.py': '5b1f09355cc7b7c02aa3b98ed76fc433cf858ed627eae2d19408ef95518ab205', 'experiments/gpt52-generalization-xhigh-20261219/startup_checks/flink-scale-r03-provider-fault-preparation/fresh-uv-a06-long-wait-fault-preparation/aihubmix-native-diagnostic-candidate/route.py': '17828b791629aaa16bae870dd44d30b679d795a90b1af9fb1a93be4513d752ad', 'experiments/gpt52-generalization-xhigh-20261219/startup_checks/flink-scale-r03-provider-fault-preparation/fresh-uv-a06-long-wait-fault-preparation/aihubmix-native-diagnostic-candidate/prebody_child.py': '9814765bef6bc092be9f9621acf322831257eecfb7529ba7f9532bc665ba2746', 'experiments/gpt52-generalization-xhigh-20261219/startup_checks/flink-scale-r03-provider-fault-preparation/fresh-uv-a06-long-wait-fault-preparation/aihubmix-native-diagnostic-candidate/prebody_parent.py': '4c39ff5a2333a3f05455f7c3b5e763366522b135b774997fad533d9a3b5bf9e8', 'experiments/gpt52-generalization-xhigh-20261219/startup_checks/flink-scale-r03-provider-fault-preparation/fresh-uv-a06-long-wait-fault-preparation/aihubmix-native-diagnostic-candidate/sse_child.py': '3cc0f2f2007fcdd8d7f2ab977c7b153fc61b48254f06fea17453e7b6c701efe1', 'experiments/gpt52-generalization-xhigh-20261219/startup_checks/flink-scale-r03-provider-fault-preparation/fresh-uv-a06-long-wait-fault-preparation/aihubmix-native-diagnostic-candidate/sse_parent.py': 'f7b147f2643f0d7565336169a54277bafbb5cad098ebdfb729641feef0fedb49', 'scripts/probe_native_azure_sse.py': '76615bc27ecee3ef65167bf60f2baf1bbc88b23a128bfc399e23b70f38890448', 'scripts/probe_native_azure_single.py': 'b751365ea36353a892a5f8f9de1767b8daccda39c07e822f09a447de9c8b8f19', 'scripts/run_generalization_xhigh.py': '185cfeab833cf88bef283e892445d90df9ca68ce8b6d05285ce6cc0a22b4050f', 'scripts/run_generalization_xhigh_sse_candidate.py': '2e7439fbdcbf18a7c9589550f561b77e16c8666afe045b645ba35b5c4661a217', 'scripts/tatu_network.py': '599459146ed0d884d5f90a8bb534c0bbe28ca6b759e0f38d8817cd452a729906', 'scripts/gpt52_gateway_timeout.py': '1428325ee08f2966ddd40f0cb5edcc10dafe90f2abf1628f0fe53100ed882f8e', 'scripts/gpt52_gateway_connection_policy.py': '34f36528dfa6ed31466ac62e1e0f555ae5c4a226b9809375c5f7a1c734a66b34', 'scripts/gpt52_frozen_agent_install.py': '790e33e113c57e5cfd11f324116af1f1eb202fb0a3551d18170bba3619c35023', 'scripts/gateway_log_retention_candidate.py': '6f9fffcac6dca44a9874f11db4738b085c367590729a9e773da459860e4715cd', 'experiments/stable-runtime-20261219/postbody-recovery/AUTHENTICATED_GPT52_BACKEND_CATALOG.json': 'b7a72f5911db42f4775fb143088edc03b8088a52fb7aab205ee4f4bc3b302dde', 'skill-repair-benchmark/.venv/lib/python3.12/site-packages/litellm/proxy/common_request_processing.py': '02f0bbddd36dd0699243028921b3c8c98576034c32552d2b5b42a61d2b50f7a7'}
AIHUB_PROFILE_SHA256 = {'short': '9015cbb46377b8942e68562a1575df0f99ff6f857b8b7f744e5682ba1be7513b', 'long': '949926ad288a33975339a8398d62887a11702baacf87e40f09215f722da747f3'}


def load_aihub_component(name):
    """Fixed reviewed stdlib module; no native imports, credential read or pyc write."""
    import types
    assert name in AIHUB_COMPONENT_SHA256
    path = checked_public_file(AIHUB_DIRECTORY / name, AIHUB_DIRECTORY)
    data = path.read_bytes()
    assert hashlib.sha256(data).hexdigest() == AIHUB_COMPONENT_SHA256[name]
    module = types.ModuleType("reviewed_aihub_" + name.replace(".", "_"))
    module.__file__ = str(path)
    exec(compile(data, str(path), "exec"), module.__dict__)
    return module


def backend_route_contract():
    """Requested AIHUB route; diagnostics retain their actual execution identities."""
    return {"schema": "controlled-AIHUBMIX-GPT52-formal-route-v1",
        "base_url": AIHUB_BASE_URL, "requested_backend": "AIHUBMIX-default",
        "requested_model": "ai360/gpt-5.2", "upstream_model": "gpt-5.2",
        "route_helper_sha256": AIHUB_COMPONENT_SHA256["route.py"],
        "actual_short_evidence": AIHUB_SHORT_EVIDENCE.copy(),
        "actual_diagnostic_identity": DIAGNOSTIC_IDENTITY.copy(),
        "scope": "Pending Flink trials only; retained historical nonstream deployer is not relabeled",
        "long_wait_reliability_or_fault_rootcause_proven": False,
        "formal_request_generation_budget_changed": False}


def checked_public_file(path, within=ROOT):
    path = Path(path)
    assert path.is_absolute() and path.resolve().is_relative_to(Path(within).resolve())
    for node in (path, *path.parents):
        if node == ROOT.parent:
            break
        assert not node.is_symlink(), "Public evidence symlink forbidden"
    assert path.is_file()
    return path


def validate_backend_route(plan):
    expected = backend_route_contract()
    assert plan.get("provider_route") == expected, "Controlled AIHUB backend metadata changed before credentials"
    assert plan["backend_route_helper_sha256"] == expected["route_helper_sha256"]
    proof = AIHUB_SHORT_EVIDENCE
    review = checked_public_file(proof["review_file"], AIHUB_DIRECTORY)
    result = checked_public_file(proof["result_file"], BATCH / "provider_probes")
    adoption = checked_public_file(proof["root_adoption_file"], AIHUB_DIRECTORY)
    ledger = checked_public_file(proof["source_ledger_file"], AIHUB_DIRECTORY)
    assert sha(review) == proof["review_sha256"] and sha(result) == proof["result_sha256"]
    assert sha(adoption) == proof["root_adoption_sha256"] and sha(ledger) == proof["source_ledger_sha256"]
    reviewed, adopted, actual = (json.loads(p.read_bytes()) for p in (review, adoption, result))
    assert reviewed["review_complete"] is True and reviewed["actual_short_functional_evidence_passed"] is True
    assert reviewed["eligible_for_formal_transport_evidence"] is True and reviewed["blocking_findings"] == []
    assert reviewed["actual_result_sha256"] == proof["result_sha256"]
    assert reviewed["source_ledger_sha256"] == proof["source_ledger_sha256"]
    assert adopted["root_adopted"] is True
    assert adopted["proof_sha256"]["INDEPENDENT_ACTUAL_SHORT_REVIEW.json"] == proof["review_sha256"]
    assert adopted["proof_sha256"]["ACTUAL_SOURCE_HASHES.json"] == proof["source_ledger_sha256"]
    for key, value in DIAGNOSTIC_IDENTITY.items():
        assert actual[key] == value, "Actual diagnostic identity cannot be relabeled"
    assert actual["passed"] is True and actual["requested_backend"] == "AIHUBMIX-default"
    for name, digest in AIHUB_COMPONENT_SHA256.items():
        assert sha(checked_public_file(AIHUB_DIRECTORY / name, AIHUB_DIRECTORY)) == digest
    return expected


def validate_provider_compatibility(provider, plan):
    route = validate_backend_route(plan)
    proofs = validate_sse_provider_evidence(plan)
    assert provider.get("root_adopted") is True and provider.get("provider_profile") == "native-AIHUBMIX-SSE-short-and-long-diagnostics-v1"
    assert provider.get("actual_diagnostic_identity") == DIAGNOSTIC_IDENTITY
    assert provider.get("validation_controller_sha256") == plan["controller_sha256"] == sha(__file__)
    assert provider.get("validation_plan_sha256") == sha(BATCH / "plan.json")
    assert provider.get("backend_route") == route and provider.get("sse_transport") == plan["sse_transport"]
    assert provider.get("actual_provider_evidence") == proofs
    certificate = checked_public_file(provider["compatibility_certificate_file"], BATCH / "startup_checks")
    assert certificate == AIHUB_FORMAL_DIRECTORY / "AIHUBMIX_PROVIDER_COMPATIBILITY_CERTIFICATE.json"
    assert sha(certificate) == provider["compatibility_certificate_sha256"]
    certified = json.loads(certificate.read_bytes())
    assert certified["schema"] == "Flink-native-AIHUBMIX-SSE-provider-compatibility-v1"
    assert certified["passed"] is True and certified["root_adopted"] is True
    assert type(certified["new_model_calls"]) is int and certified["new_model_calls"] == 0
    for key in ("validation_controller_sha256", "validation_plan_sha256", "actual_diagnostic_identity"):
        assert certified[key] == provider[key]
    assert certified["backend_route"] == route and certified["sse_transport"] == plan["sse_transport"]
    assert certified["actual_provider_evidence"] == proofs
    assert provider.get("functional_reply_kind") == "actual AIHUB short forced function and separately approved long SSE diagnostic; frontend nonstream"
    return provider["compatibility_certificate_sha256"]


def sse_transport_contract():
    return {"schema": "Flink-fixed-AIHUBMIX-SSE-transport-v1",
        "epoch": "flink-fixed-AIHUBMIX-SSE-v1", "task": "flink-query",
        "parent_source": SOURCE_FILES["sse_parent_sha256"],
        "child_source": SOURCE_FILES["sse_child_sha256"],
        "parent_sha256": sha(ROOT / SOURCE_FILES["sse_parent_sha256"]),
        "child_sha256": sha(ROOT / SOURCE_FILES["sse_child_sha256"]),
        "frontend_stream": False, "upstream_stream": True,
        "allowed_wire_delta": ["stream=true", "stream_options.include_usage=true"],
        "output_cap_policy": "preserve original presence and value; unspecified remains unspecified",
        "collection_elapsed_seconds": 3600, "close_seconds": 10,
        "native_retry_policy_changed": False, "formal_parent_iterations": 60,
        "native_idle_seconds": 3600, "formal_wall_seconds": 21600,
        "historical_nonstream_provider_proof_is_SSE_proof": False,
        "long_wait_stability_or_900_boundary_proven": False}


def validate_sse_transport_plan(plan):
    assert plan.get("sse_transport") == sse_transport_contract(), "Exact new SSE epoch required before credentials"
    assert plan["sse_parent_sha256"] == plan["sse_transport"]["parent_sha256"]
    assert plan["sse_child_sha256"] == plan["sse_transport"]["child_sha256"]
    expected = {
        "skill-repair-benchmark/src/benchflow/providers/litellm_config.py": "81867e463878fa07947cb6931e9503197b46a5789f7d059e1de7799420a59392",
        "skill-repair-benchmark/src/benchflow/providers/litellm_runtime.py": "7177a2a41ea1d805e2dff4497448bc9141b722254ee4baf6a77e928c32a6308d",
        "skill-repair-benchmark/src/benchflow/providers/litellm_logging.py": "70e7029deb03bc0a6d3de72d9f2edadbf269c3579193b5f6c269a07bac3d6681",
        "skill-repair-benchmark/.venv/lib/python3.12/site-packages/litellm/llms/openai/openai.py": "847fa3da3f31f669695dec3c4934bdc20e9750ad4ecda28f343b1af93f8711f6",
        "skill-repair-benchmark/.venv/lib/python3.12/site-packages/litellm/llms/custom_httpx/aiohttp_transport.py": "2ef66e1c27a4146775ede4a19f5b6f4321659785ad774e655cc83846d44cfa49",
        "skill-repair-benchmark/.venv/lib/python3.12/site-packages/openai/_streaming.py": "3178ebb721f4ff3cda6d479520ba2bddcdc7096e2a99827c6a0bc150fe44534a",
        "skill-repair-benchmark/.venv/lib/python3.12/site-packages/openai/lib/streaming/chat/_completions.py": "df1c194a233bb80dfb1aac694a04cd5906defe29c279c2641d846de2aa8d2aa4",
        "skill-repair-benchmark/.venv/lib/python3.12/site-packages/openai/_version.py": "46f399cea7330df998e07f49f8eb6a820a137a93d640a20b6e565906ab984140"}
    assert plan.get("sse_host_sdk_sources") == expected
    for relative, digest in expected.items():
        assert sha(checked_public_file(ROOT / relative)) == digest, "Host SSE SDK source changed"
    assert plan.get("sse_host_versions") == {"openai": "2.38.0", "litellm": "1.91.0", "httpx": "0.28.1", "aiohttp": "3.14.3"}
    return plan["sse_transport"]


def validate_sse_provider_evidence(plan):
    """Both actual diagnostics are required; no future long result is fabricated."""
    transport = validate_sse_transport_plan(plan)
    proofs = plan.get("sse_provider_evidence")
    assert isinstance(proofs, dict) and set(proofs) == {"short", "long"}, "Actual short AND long evidence required before credentials"
    assert proofs["short"] == AIHUB_SHORT_EVIDENCE, "Known actual short proof changed"
    required_keys = set(AIHUB_SHORT_EVIDENCE)
    expected_transport_sources = {str(AIHUB_DIRECTORY.relative_to(ROOT) / name): digest
        for name, digest in AIHUB_COMPONENT_SHA256.items()}
    expected_transport_sources[str(AIHUB_DIRECTORY.relative_to(ROOT) / "probe_native_aihubmix_sse_candidate.py")] = DIAGNOSTIC_IDENTITY["execution_driver_sha256"]
    for profile in ("short", "long"):
        proof = proofs[profile]
        assert isinstance(proof, dict) and set(proof) == required_keys, "Missing actual long terminal proof"
        if profile == "long":
            assert proof == AIHUB_LONG_EVIDENCE, "Known actual long proof changed"
        assert proof["profile"] == profile and proof["profile_sha256"] == AIHUB_PROFILE_SHA256[profile]
        assert proof["execution_driver_sha256"] == DIAGNOSTIC_IDENTITY["execution_driver_sha256"]
        result_file = checked_public_file(proof["result_file"], BATCH / "provider_probes")
        directory = result_file.parent
        assert result_file.name == "RESULT.json" and directory.name.startswith("native-aihubmix-sse-" + profile + "-")
        review_file = checked_public_file(proof["review_file"], AIHUB_DIRECTORY)
        ledger_file = checked_public_file(proof["source_ledger_file"], AIHUB_DIRECTORY)
        assert review_file.parent == ledger_file.parent and review_file.parent.name == "actual-" + profile + "01-independent-review"
        adoption_file = checked_public_file(proof["root_adoption_file"], AIHUB_DIRECTORY)
        assert adoption_file == AIHUB_DIRECTORY / ("root-" + profile + "01-approval") / ("ROOT_ACTUAL_" + profile.upper() + "_EVIDENCE_ADOPTION.json")
        for path, key in ((result_file,"result_sha256"),(review_file,"review_sha256"),(ledger_file,"source_ledger_sha256"),(adoption_file,"root_adoption_sha256")):
            assert sha(path) == proof[key], "Actual provider evidence hash changed"
        result, review, ledger, adoption = (json.loads(p.read_bytes()) for p in (result_file, review_file, ledger_file, adoption_file))
        assert result["schema"] == "single-native-AIHUBMIX-SSE-diagnostic-v1" and result["profile"] == profile
        for key in ("passed", "response_gate", "owned_proxy_exited", "gateway_logs_retained", "canonical_files_unchanged"):
            assert result[key] is True
        assert result["formal_trial"] is False and result["task_score"] is None and result["errors"] == []
        for key in ("frontend_requests_submitted", "native_provider_exchanges"):
            assert type(result[key]) is int and result[key] == 1
        assert result["front_status"] == 200 and result["actual_native_model"] == "gpt-5.2-2025-12-11"
        assert result["requested_backend"] == "AIHUBMIX-default" and result["network_environment"] == plan["network_environment"]
        for key, value in DIAGNOSTIC_IDENTITY.items():
            assert result[key] == value, "Actual utility/driver/source plan/validation identity changed"
        assert result["profile_sha256"] == proof["profile_sha256"]
        assert result["sse_terminal_gate"]["passed"] is True and result["prebody_gate"]["passed"] is True
        assert result["sse_callback_gate"]["passed"] is True
        assert result["sse_terminal_gate"]["actual_requests"] == result["prebody_gate"]["model_sends"] == result["sse_callback_gate"]["matched_responses"] == 1
        assert result["prebody_gate"]["original_connect_budget_seconds"] == 3600
        assert result["installation"]["installation_identity_verified"] is True
        assert result["installation"]["actual_proxy_pid"] == result["proxy_pid"]
        assert result["installation"]["parent_source_sha256"] == transport["parent_sha256"]
        assert result["installation"]["child_source_sha256"] == transport["child_sha256"]
        assert review["review_complete"] is True and review["terminal_review_complete"] is True
        assert review["eligible_for_formal_transport_evidence"] is True and review["blocking_findings"] == []
        assert review["actual_result_sha256"] == proof["result_sha256"] and review["source_ledger_sha256"] == proof["source_ledger_sha256"]
        assert review["actual_result_file"] == result_file.relative_to(ROOT).as_posix()
        assert review["exact_profile_sha256"] == proof["profile_sha256"]
        assert review["reviewed_transport_sources"] == expected_transport_sources
        assert review["execution_utility_controller_sha256"] == DIAGNOSTIC_IDENTITY["execution_utility_controller_sha256"]
        assert review["execution_facade_driver_sha256"] == DIAGNOSTIC_IDENTITY["execution_driver_sha256"]
        for key in ("source_scientific_plan_sha256", "validation_controller_sha256"):
            assert review[key] == DIAGNOSTIC_IDENTITY[key]
        assert ledger["execution_source_sha256"] == AIHUB_DIAGNOSTIC_EXECUTION_SOURCES
        assert ledger["actual_execution_utility_controller_sha256"] == DIAGNOSTIC_IDENTITY["execution_utility_controller_sha256"]
        assert ledger["actual_diagnostic_facade_driver_sha256"] == DIAGNOSTIC_IDENTITY["execution_driver_sha256"]
        assert ledger["source_scientific_plan_sha256"] == DIAGNOSTIC_IDENTITY["source_scientific_plan_sha256"]
        assert ledger["validation_controller_sha256"] == DIAGNOSTIC_IDENTITY["validation_controller_sha256"]
        assert ledger["two_complete_public_private_hash_snapshots_equal"] is True
        snapshot_relative = Path(ledger["execution_snapshot_directory"])
        assert not snapshot_relative.is_absolute()
        snapshots = checked_public_file(ROOT / snapshot_relative / "EXECUTION_PLAN.json", review_file.parent / "execution_snapshot").parent
        assert snapshots == review_file.parent / "execution_snapshot"
        assert sha(snapshots / "EXECUTION_PLAN.json") == DIAGNOSTIC_IDENTITY["source_scientific_plan_sha256"]
        for relative, digest in AIHUB_DIAGNOSTIC_EXECUTION_SOURCES.items():
            path = checked_public_file(snapshots / relative, snapshots)
            assert sha(path) == digest, "Actual diagnostic source snapshot changed"
            assert ledger["execution_source_snapshot_sha256"][path.relative_to(ROOT).as_posix()] == digest
        assert adoption["root_adopted"] is True
        if profile == "short":
            assert proof["root_adoption_sha256"] == AIHUB_SHORT_EVIDENCE["root_adoption_sha256"]
            assert adoption["proof_sha256"]["INDEPENDENT_ACTUAL_SHORT_REVIEW.json"] == proof["review_sha256"]
            assert adoption["proof_sha256"]["ACTUAL_SOURCE_HASHES.json"] == proof["source_ledger_sha256"]
        else:
            # Future root actual adoption, not a self-reported passed flag.
            for key in ("result_sha256", "review_sha256", "source_ledger_sha256"):
                assert adoption["actual_" + key] == proof[key]
            assert adoption["profile_sha256"] == proof["profile_sha256"]
            assert adoption["actual_diagnostic_identity"] == DIAGNOSTIC_IDENTITY
            assert adoption["actual_long_terminal_evidence_adopted"] is True
        sources = ledger["source_files_sha256"]
        actual_files = {p.relative_to(ROOT).as_posix() for p in directory.rglob("*") if p.is_file()}
        assert actual_files <= sources.keys() and sources[result_file.relative_to(ROOT).as_posix()] == proof["result_sha256"]
        required = {"RESULT.json", "ROOT_APPROVAL_IDENTITY.json", "FRONT_REQUEST.json", "FRONT_RESPONSE.safe.json", "LLM_TRAJECTORY.safe.json",
                    "gateway-sse/SSE_TERMINAL_GATE.json", "gateway-sse/SSE_CALLBACK_GATE.json", "gateway-logs/GATEWAY_LOG_RETENTION.json"}
        assert {str(directory.relative_to(ROOT) / name) for name in required} <= actual_files
        for relative, digest in sources.items():
            path = Path(relative)
            assert not path.is_absolute() and not {".local", ".aws", ".codex"}.intersection(path.parts) and not path.name.startswith(".env")
            assert sha(checked_public_file(ROOT / path)) == digest
        for relative, digest in expected_transport_sources.items():
            assert sha(checked_public_file(ROOT / relative)) == digest
    return proofs


def sse_observer(out, recovery):
    plan = json.loads((BATCH / "plan.json").read_text())
    validate_sse_transport_plan(plan)
    SSEInjectionRuntime = load_aihub_component("sse_parent.py").SSEInjectionRuntime
    from benchflow.providers import litellm_runtime
    return SSEInjectionRuntime(out, child_source=ROOT / SOURCE_FILES["sse_child_sha256"],
        child_sha256=plan["sse_child_sha256"], proxy_url=plan["network_environment"]["host_proxy"],
        private_root=ROOT / ".local/gpt52-aihubmix-sse-vault" / BATCH.name / out.relative_to(BATCH),
        enabled=True).install(litellm_runtime, prebody_owner=recovery)


def sse_terminal_evidence(sse, logger, exchanges):
    try:
        processes = [record.get("process") for record in logger.records.values()]
        assert len(processes) == 1 and processes[0] is not None
        process = processes[0]
        installed = sse.verify_installation(proxy_pid=process.pid)
        assert installed["installation_identity_verified"] is True
        after = sse.capture(proxy_process=process, phase="after-stop")
        gate = sse.terminal_gate(proxy_process=process, expected_requests=len(exchanges))
        assert gate["passed"] is True
        callback_gate = sse.callback_gate(exchanges)
        assert callback_gate["passed"] is True
        assert process.poll() is not None
        return {**gate, "callback_gate": callback_gate, "actual_proxy_pid": process.pid, "after_stop_capture": after,
                "failure_classes": []}
    except BaseException as exc:
        return {"passed": False, "failure_classes": ["SSE_terminal_evidence_invalid"], "error_class": type(exc).__name__}


def formal_sse_route_evidence(sse, logger, plan):
    processes = [record.get("process") for record in logger.records.values()]
    assert len(processes) == 1 and processes[0] is not None
    installed = sse.verify_installation(proxy_pid=processes[0].pid)
    assert installed["installation_identity_verified"] is True
    return {"installation_identity_verified": True, "actual_proxy_pid": processes[0].pid,
            "sse_transport": plan["sse_transport"], "installation": installed,
            "scope": "actual source/PID installation only; terminal aggregation gate recorded separately"}


def formal_route_evidence(recovery, logger, plan):
    processes = [record.get("process") for record in logger.records.values()]
    assert len(processes) == 1 and processes[0] is not None
    installed = recovery.verify_installation(proxy_pid=processes[0].pid)
    assert installed["installation_identity_verified"] is True
    assert installed["child_source_sha256"] == plan["prebody_connection_recovery"]["child_helper_sha256"]
    assert installed["parent_source_sha256"] == plan["prebody_connection_recovery"]["parent_helper_sha256"]
    assert installed["actual_config_projection_sha256"] == recovery.expected["public_config_projection_sha256"]
    return {"passed": True, "actual_base_url": AIHUB_BASE_URL, "requested_backend": "AIHUBMIX-default",
            "actual_proxy_pid": processes[0].pid, "public_config_projection_sha256": installed["actual_config_projection_sha256"],
            "child_source_sha256": installed["child_source_sha256"], "parent_source_sha256": installed["parent_source_sha256"],
            "evidence_basis": "Actual PID/source-bound public projection enforces the exact AIHUBMIX API base on all six deployments",
            "actual_backend_served_or_longwait_reliability_independently_proven": False}


def validate_infrastructure_plan(plan):
    for key, relative in SOURCE_FILES.items():
        assert plan[key] == sha(ROOT / relative), "Prepared infrastructure source changed"
    validate_backend_route(plan)
    validate_sse_transport_plan(plan)
    frozen = plan["frozen_agent_install"]
    assert frozen["helper_sha256"] == sha(ROOT / "scripts/gpt52_frozen_agent_install.py")
    assert frozen["helper_sha256"] == "790e33e113c57e5cfd11f324116af1f1eb202fb0a3551d18170bba3619c35023"
    manifest = Path(frozen["manifest_path"])
    if not manifest.is_absolute():
        manifest = ROOT / manifest
    assert not manifest.is_symlink() and manifest.resolve() == (ROOT / "experiments/stable-runtime-20261219/frozen-agent-install/R1_CONSTRAINTS_CANDIDATE.json").resolve()
    assert frozen["manifest_sha256"] == sha(manifest) == "94e77ea2451b915bc2d95ca215b197d300e3082df55f3f79330175008bfde74e"
    recovery = plan["prebody_connection_recovery"]
    assert recovery["child_helper_sha256"] == sha(AIHUB_DIRECTORY / "prebody_child.py") == AIHUB_COMPONENT_SHA256["prebody_child.py"]
    assert recovery["parent_helper_sha256"] == sha(AIHUB_DIRECTORY / "prebody_parent.py") == AIHUB_COMPONENT_SHA256["prebody_parent.py"]
    assert recovery["approved_api_base"] == AIHUB_BASE_URL
    return manifest


def configure_env():
    global _FROZEN_AGENT_INSTALL
    planpath = BATCH / "plan.json"
    assert planpath.is_file(), "Prepared protocol required before credentials or model calls"
    prepared_plan = json.loads(planpath.read_text())
    assert prepared_plan["controller_sha256"] == sha(__file__), "Prepared protocol source changed before credential loading"
    manifest = validate_infrastructure_plan(prepared_plan)
    validate_sse_provider_evidence(prepared_plan)
    network = prepared_plan["network_environment"]
    assert isinstance(network, dict) and {"runtime_sha256", "host_proxy", "private_config_sha256"} <= network.keys()
    runtime_path = ROOT / ".local/tatu-network/runtime.json"
    assert sha(runtime_path) == network["runtime_sha256"], "Reviewed transport runtime changed"
    runtime = json.loads(runtime_path.read_text())
    assert runtime["proxy_url"] == network["host_proxy"]
    assert runtime["target_tls_verification_enabled"] is True
    assert sha(Path(runtime["private_directory"]) / "config.yaml") == network["private_config_sha256"]
    if _FROZEN_AGENT_INSTALL is None:
        candidate = FrozenAgentInstall(manifest)
        candidate.install()
        _FROZEN_AGENT_INSTALL = candidate
    else:
        assert _FROZEN_AGENT_INSTALL.manifest_path.resolve() == manifest.resolve()
        _FROZEN_AGENT_INSTALL.install()
    route = load_aihub_component("route.py")
    _base_configure_env()
    assert route.apply_gpt52_aihubmix_route(approved=True, requested_model="ai360/gpt-5.2")["applied"] is True
    apply_tatu_proxy()
    apply_gpt52_gateway_timeout()
    install_gpt52_gateway_connection_policy()
    return network


def log_observer(out, purpose):
    plan = json.loads((BATCH / "plan.json").read_text())
    assert plan["gateway_log_retention_helper_sha256"] == sha(ROOT / "scripts/gateway_log_retention_candidate.py")
    from benchflow.providers import litellm_runtime
    return GatewayLogRetention(
        private_root=ROOT / ".local/gateway-log-vault" / BATCH.name / out.relative_to(BATCH),
        public_root=out / "gateway-logs", installation_purpose=purpose).install(litellm_runtime)


def connection_recovery_observer(out):
    plan = json.loads((BATCH / "plan.json").read_text())
    validate_infrastructure_plan(plan)
    PrebodyInjectionRuntime = load_aihub_component("prebody_parent.py").PrebodyInjectionRuntime
    from benchflow.providers import litellm_runtime
    return PrebodyInjectionRuntime(out,
        child_source=AIHUB_DIRECTORY / "prebody_child.py",
        child_sha256=plan["prebody_connection_recovery"]["child_helper_sha256"],
        proxy_url=plan["network_environment"]["host_proxy"]).install(litellm_runtime)


def valid_gpt52_response_model(value):
    if value in {"gpt-5.2", "benchflow-ai360-gpt-5.2", "benchflow-ai360-gpt-5.2-responses-bridge"}:
        return True
    if not isinstance(value, str):
        return False
    try:
        return datetime.strptime(value, "gpt-5.2-%Y-%m-%d").strftime("gpt-5.2-%Y-%m-%d") == value
    except ValueError:
        return False


def native_callback_gate(exchanges):
    """Validate transport/provenance; finish reason, text and reward are unrestricted."""
    failures = []
    if not isinstance(exchanges, list) or not exchanges:
        return {"passed": False, "callbacks": 0, "failure_classes": ["missing_native_callbacks"]}
    for ordinal, exchange in enumerate(exchanges, 1):
        try:
            request = exchange["request"]["body"]
            response = exchange["response"]
            body = response["body"]
            assert response["status_code"] == 200, "provider_non200"
            assert not (exchange.get("error") or response.get("error") or body.get("error")), "provider_error"
            assert request.get("model") == exchange.get("metadata", {}).get("provider_model") == "gpt-5.2", "provider_model_mismatch"
            assert request.get("reasoning_effort") == "xhigh", "effort_mismatch"
            assert valid_gpt52_response_model(body.get("model")), "response_model_mismatch"
            usage = body.get("usage")
            assert isinstance(usage, dict), "missing_usage"
            fields = (("prompt_tokens", "completion_tokens", "total_tokens") if "prompt_tokens" in usage
                      else ("input_tokens", "output_tokens", "total_tokens"))
            assert all(type(usage.get(key)) is int and usage[key] >= 0 for key in fields) and usage["total_tokens"] > 0, "invalid_usage"
        except (AssertionError, KeyError, TypeError, AttributeError) as exc:
            reason = str(exc) if type(exc) is AssertionError else "malformed_callback"
            failures.append({"ordinal": ordinal, "class": reason})
    return {"passed": not failures, "callbacks": len(exchanges), "failures": failures,
            "failure_classes": sorted({entry["class"] for entry in failures})}


def validate_connection_events(events, *, proxy_pid, expected_model_sends):
    assert type(proxy_pid) is int and proxy_pid > 1
    assert type(expected_model_sends) is int and expected_model_sends > 0
    assert isinstance(events, list) and events
    groups = {}
    last_time = -math.inf
    for event in events:
        assert type(event.get("pid")) is int and event["pid"] == proxy_pid
        assert event.get("original_connect_budget_seconds") == 3600
        stamp = event.get("monotonic")
        assert type(stamp) in (int, float) and math.isfinite(stamp) and stamp >= last_time
        last_time = stamp
        ordinal = event.get("request_ordinal")
        assert type(ordinal) is int and ordinal > 0
        groups.setdefault(ordinal, []).append(event)
    assert sorted(groups) == list(range(1, expected_model_sends + 1))
    total_attempts = 0
    for entries in groups.values():
        cursor, attempt = 0, 1
        while True:
            assert attempt <= 3 and cursor+1 < len(entries)
            begin, outcome = entries[cursor:cursor+2]
            assert begin["event"] == "connect_begin" and type(begin["attempt"]) is int and begin["attempt"] == attempt
            assert type(outcome["attempt"]) is int and outcome["attempt"] == attempt
            total_attempts += 1
            cursor += 2
            if outcome["event"] == "connect_failed":
                assert isinstance(outcome.get("error_class"), str) and outcome["error_class"]
                attempt += 1
                continue
            assert outcome["event"] == "connect_returned"
            assert cursor == len(entries)-1
            sent = entries[cursor]
            assert sent["event"] == "model_send_entered" and type(sent["attempt"]) is int and sent["attempt"] == 0
            break
    return {"passed": True, "model_sends": len(groups), "connector_attempts": total_attempts,
            "per_connection_max_attempts": 3, "original_connect_budget_seconds": 3600}


def recovery_terminal_gate(recovery, logger, *, expected_model_sends):
    try:
        processes = [record.get("process") for record in logger.records.values()]
        assert len(processes) == 1 and processes[0] is not None
        pid = processes[0].pid
        installed = recovery.verify_installation(proxy_pid=pid)
        journal = recovery.evidence / "CONNECTION_ATTEMPTS.jsonl"
        events = [json.loads(line) for line in journal.read_text().splitlines()]
        result = validate_connection_events(events, proxy_pid=pid, expected_model_sends=expected_model_sends)
        return {**result, "installation": installed, "journal_sha256": sha(journal), "failure_classes": []}
    except (Exception,):
        return {"passed": False, "failure_classes": ["prebody_recovery_terminal_evidence_invalid"]}


def frozen_install_terminal_gate(out, plan):
    try:
        paths = list(out.glob("jobs/skillopt/*/agent/FROZEN_AGENT_INSTALL.json"))
        assert len(paths) == 1
        report = json.loads(paths[0].read_text())
        manifest = Path(plan["frozen_agent_install"]["manifest_path"])
        if not manifest.is_absolute():
            manifest = ROOT / manifest
        expected = json.loads(manifest.read_text())
        assert report.get("passed") is True and report["actual_packages"] == 171
        assert report["actual_versions"] == expected["expected_versions"]
        assert report["manifest_sha256"] == plan["frozen_agent_install"]["manifest_sha256"]
        assert report["helper_sha256"] == plan["frozen_agent_install"]["helper_sha256"]
        assert not report["missing"] and not report["extra"] and not report["changed"]
        return {"passed": True, "evidence_sha256": sha(paths[0]), "actual_packages": 171, "failure_classes": []}
    except Exception:
        return {"passed": False, "failure_classes": ["frozen_agent_install_terminal_evidence_invalid"]}


def assert_execution_approval(task, plan):
    assert task == "flink-query", "SSE epoch is Flink-only"
    validate_infrastructure_plan(plan)
    provider_path = BATCH / "PROVIDER_PREFLIGHT.json"
    provider = json.loads(provider_path.read_text())
    assert provider.get("passed") is True and provider.get("functional_reply_gate") is True
    assert provider.get("actual_trajectory_gate") is True and provider.get("gateway_logs_retained") is True
    certificate_sha256 = validate_provider_compatibility(provider, plan)
    assert provider["network_environment"] == plan["network_environment"]
    review = json.loads((BATCH / f"AGENT_PREFLIGHT_{task}.json").read_text())
    assert review.get("requirements_reviewed") and (review.get("ready") or review.get("ready_for_formal_execution"))
    assert review["reviewed_plan_sha256"] == sha(BATCH / "plan.json")
    assert review["reviewed_frozen_agent_install"] == plan["frozen_agent_install"]
    assert review["reviewed_prebody_connection_recovery"] == plan["prebody_connection_recovery"]
    assert provider.get("prebody_recovery_gate", {}).get("passed") is True
    assert review["reviewed_backend_route"] == plan["provider_route"]
    assert review["reviewed_provider_compatibility_certificate_sha256"] == certificate_sha256
    assert review["reviewed_actual_provider_review_sha256"] == {k: v["review_sha256"] for k, v in plan["sse_provider_evidence"].items()}
    assert review["reviewed_sse_transport"] == plan["sse_transport"]
    for kind in ("plan", "provider"):
        authority = checked_public_file(review["reviewed_root_" + kind + "_adoption_file"], AIHUB_FORMAL_DIRECTORY)
        assert authority.name.startswith("ROOT_") and authority.name.endswith("ADOPTION.json")
        assert sha(authority) == review["reviewed_root_" + kind + "_adoption_sha256"]
        adopted = json.loads(authority.read_bytes())
        assert adopted["root_adopted"] is True
        assert adopted["validation_controller_sha256"] == plan["controller_sha256"]
        assert adopted["validation_plan_sha256"] == sha(BATCH / "plan.json")
        if kind == "provider":
            assert adopted["provider_sha256"] == sha(provider_path)
            assert adopted["compatibility_certificate_sha256"] == certificate_sha256
    issuer = checked_public_file(review["reviewed_environment_reuse_issuer_file"], AIHUB_FORMAL_DIRECTORY)
    assert sha(issuer) == review["reviewed_environment_reuse_issuer_sha256"]
    for kind in ("review", "adoption"):
        path = checked_public_file(review["reviewed_environment_reuse_issuer_" + kind + "_file"], AIHUB_FORMAL_DIRECTORY)
        assert sha(path) == review["reviewed_environment_reuse_issuer_" + kind + "_sha256"]
        approved = json.loads(path.read_bytes())
        assert approved["reviewed_issuer_sha256"] == sha(issuer)
        if kind == "review":
            assert approved["review_complete"] is True and approved["code_ready"] is True and approved["blocking_findings"] == []
        else:
            assert approved["root_adopted"] is True
    for key in ("controller_sha256", "resource_collector_sha256", "runtime_check_script_sha256",
                "network_helper_sha256", "gateway_timeout_helper_sha256", "gateway_log_retention_helper_sha256",
                "gateway_connection_policy_helper_sha256", "backend_route_helper_sha256", "sse_parent_sha256", "sse_child_sha256"):
        assert review["reviewed_source_sha256"][key] == plan[key], "Independent review source changed"
    assert review["reviewed_provider_preflight_sha256"] == sha(provider_path)
    canary_path = BATCH / f"RUNTIME_CANARY_{task}.json"
    assert review["reviewed_runtime_canary_sha256"] == sha(canary_path)
    assert json.loads(canary_path.read_text()).get("passed") is True
    canary_certificate = checked_public_file(review["runtime_canary_compatibility_certificate_file"], BATCH / "startup_checks")
    assert sha(canary_certificate) == review["reviewed_canary_compatibility_certificate_sha256"]
    canary_compat = json.loads(canary_certificate.read_text())
    assert canary_compat["canary_reusable"] is True and canary_compat["new_model_calls"] == 0
    assert canary_compat["new_docker_or_native_or_canary_runs"] == 0
    assert canary_compat["validation_controller_sha256"] == plan["controller_sha256"]
    assert canary_compat["current_plan_sha256_at_validation"] == sha(BATCH / "plan.json")
    assert canary_compat["original_report_sha256"] == sha(canary_path)
    assert not json.loads((BATCH / "AUDIT.json").read_text()).get("blocking_findings")
    for prior in list(TASKS)[:list(TASKS).index(task)]:
        assert json.loads((BATCH / f"PUBLICATION_VERIFIED_{prior}.json").read_text()).get("remote_files_verified") is True


def now():
    return datetime.now(timezone.utc).isoformat()


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def runpath(task, split, trial):
    default = BATCH / "runs" / task / split / f"run_{trial:02d}"
    if not (BATCH / "plan.json").exists():
        return default
    spec = json.loads((BATCH / "plan.json").read_text())["tasks"][task]
    slot = next(e for e in spec["slots"] if e["split"] == split and e["trial"] == trial)
    selected = Path(slot.get("output_path", str(default)))
    assert selected.is_absolute() and selected.resolve().is_relative_to(BATCH.resolve())
    return selected


def taskpath(task, split, trial):
    return BATCH / "runtime_tasks" / task / split / f"run_{trial:02d}" / task


def prepare():
    raise RuntimeError("SSE clone never prepares/replaces task inputs. Adopt an independently reviewed metadata-only plan after actual SSE proof.")


async def probe():
    raise RuntimeError("Legacy two-request probe disabled for controlled Azure route. Use the separately reviewed isolated single-native driver with fresh root approval; no automatic new API call.")


class InputGate:
    def __init__(self, slot, out):
        self.slot, self.out = slot, out

    async def __call__(self, env):
        task = self.slot["task"]
        if task == "reserves-at-risk-calc":
            files = {"/root/data/" + Path(k).name: v for k, v in self.slot["core_sha256"].items() if k.endswith(".xlsx")}
            extra = "import openpyxl; subprocess.run(['python3','/opt/check_rar_xlsx_compat.py'],check=True,capture_output=True)"
        else:
            files = {"/app/workspace/" + k.removeprefix("environment/workspace/"): v
                     for k, v in self.slot["core_sha256"].items() if k.startswith("environment/workspace/")}
            extra = "subprocess.run(['java','-version'],check=True,capture_output=True); subprocess.run(['mvn','-version'],check=True,capture_output=True)"
        code = ("import json,hashlib,subprocess\nfrom pathlib import Path\n"
                f"expected={files!r}\n"
                "actual={k:hashlib.sha256(Path(k).read_bytes()).hexdigest() for k in expected}\n"
                "assert actual==expected\n" + extra + "\nprint(json.dumps({'passed':True,'actual_sha256':actual}))")
        check = await env.exec("python3 -c " + shlex.quote(code), user="root", timeout_sec=180)
        report = json.loads(check.stdout) if check.return_code == 0 else {"passed": False, "return_code": check.return_code}
        report["timing"] = "before agent installation and task prompt"
        write_json(self.out / "INPUT_GATE.json", report)
        if not report["passed"]:
            raise RuntimeError("Input or generic dependency control failed before formal prompting")


class KeptSandbox:
    def __init__(self, inner, recorder):
        self.inner, self.recorder = inner, recorder

    def __getattr__(self, key):
        return getattr(self.inner, key)

    async def stop(self, *args, **kwargs):
        # Drain periodic Docker probes while the container is still alive.
        # Otherwise inspect may see Running just before stop makes exec fail.
        self.recorder.stop_event.set()
        thread = self.recorder.thread
        if thread is not None and thread.is_alive():
            await asyncio.to_thread(thread.join, 60)
            if thread.is_alive():
                raise RuntimeError("Resource sampler did not quiesce before container stop")
        final_sample = await asyncio.to_thread(self.recorder.sample)
        write_json(self.recorder.directory / "RESOURCE_STOP.json", {
            "background_thread_stopped_before_container_stop": thread is None or not thread.is_alive(),
            "final_live_probe_complete": final_sample.get("probe_complete") is True,
            "final_live_containers": sum(bool(c.get("state", {}).get("Running"))
                                         for c in final_sample.get("containers", [])),
            "sample_unix_time": final_sample["unix_time"],
        })
        return await self.inner.stop(*args, **kwargs)


class EvidencePlanes:
    def __init__(self, native, task, out, recorder):
        self.native, self.task, self.out, self.recorder = native, task, out, recorder

    def __getattr__(self, key):
        return getattr(self.native, key)

    def create_environment(self, *args, **kwargs):
        env = self.native.create_environment(*args, **kwargs)
        env._keep_containers = True
        return KeptSandbox(env, self.recorder)

    async def harden_before_verify(self, *args, **kwargs):
        env = args[0] if args else kwargs["env"]
        # Freeze actual agent work before the trusted grader can alter anything.
        archive = "/tmp/xhigh-agent-output.tar.gz"
        if self.task == "flink-query":
            cmd = "tar --exclude=./data --exclude=./.agents --exclude=./.openhands --exclude=./.git --exclude=./.env -czf " + archive + " -C /app/workspace ."
        else:
            cmd = "tar -czf " + archive + " -C /root output"
        code = await env.exec(cmd, user="root", timeout_sec=180)
        if code.return_code != 0:
            write_json(self.out / "OUTPUT_EXPORT.json", {"passed": False, "return_code": code.return_code})
            raise RuntimeError("Actual agent output export failed; not publishable")
        local = self.out / "actual-output.tar.gz"
        await env.download_file(archive, local)
        write_json(self.out / "OUTPUT_EXPORT.json", {"passed": True, "timing": "after agent exit, before verifier hardening",
                   "sha256": sha(local), "bytes": local.stat().st_size, "source": "/app/workspace excluding original data and agent state" if self.task == "flink-query" else "/root/output"})
        await asyncio.to_thread(self.recorder.sample)
        return await self.native.harden_before_verify(*args, **kwargs)


def worker(args):
    assert args.task == "flink-query", "SSE epoch is Flink-only"
    prekey_plan = json.loads((BATCH / "plan.json").read_text())
    assert_execution_approval(args.task, prekey_plan)
    network = configure_env()
    if args.task == "flink-query":
        os.environ["DOCKER_DEFAULT_PLATFORM"] = "linux/amd64"
    else:
        os.environ.pop("DOCKER_DEFAULT_PLATFORM", None)
    plan = json.loads((BATCH / "plan.json").read_text())
    assert plan["controller_sha256"] == sha(__file__), "Prepared protocol code changed"
    assert plan["resource_collector_sha256"] == sha(ROOT / "scripts/generalization_resources.py"), "Resource collector changed"
    assert plan["network_helper_sha256"] == sha(ROOT / "scripts/tatu_network.py")
    assert plan["gateway_timeout_helper_sha256"] == sha(ROOT / "scripts/gpt52_gateway_timeout.py")
    assert plan["gateway_connection_policy_helper_sha256"] == sha(ROOT / "scripts/gpt52_gateway_connection_policy.py")
    assert plan["upstream_transport_timeout_seconds"] == TIMEOUT_SECONDS
    assert_execution_approval(args.task, plan)
    slot = next(e for e in plan["tasks"][args.task]["slots"] if e["split"] == args.split and e["trial"] == args.trial)
    task = Path(slot["task_path"])
    for rel, digest in slot["prepared_sha256"].items():
        assert sha(task / rel) == digest, rel
    bundle = BATCH / "frozen" / args.task / "skills"
    assert skill_hash(bundle) == plan["tasks"][args.task]["frozen_skill_sha256"]
    out = runpath(args.task, args.split, args.trial)
    out.mkdir(parents=True, exist_ok=False)
    execution_plan = (BATCH / "plan.json").read_bytes()
    assert json.loads(execution_plan) == plan, "Execution plan changed after approval"
    (out / "EXECUTION_PLAN.json").write_bytes(execution_plan)
    write_json(out / "slot.json", {**slot, "started_at": now(), "reasoning_effort": "xhigh", "parent_iteration_limit": 60,
               "upstream_transport_timeout_seconds": TIMEOUT_SECONDS})
    write_json(out / "NETWORK_ENVIRONMENT.json", network)
    apply_gpt52_gateway_timeout(evidence_path=out / "GATEWAY_TIMEOUT_CONFIG.json")
    install_gpt52_gateway_connection_policy(evidence_path=out / "GATEWAY_CONNECTION_POLICY.json")
    observer = log_observer(out, "formal-trial")
    try:
        recovery_observer = connection_recovery_observer(out)
        try:
            sse = sse_observer(out, recovery_observer)
        except BaseException as primary:
            try:
                recovery_observer.uninstall()
            except BaseException as cleanup:
                primary.add_note("prebody_uninstall_error_class=" + type(cleanup).__name__)
            raise
    except BaseException as primary:
        try:
            observer.uninstall()
        except BaseException as cleanup:
            primary.add_note("logger_uninstall_error_class=" + type(cleanup).__name__)
        try:
            write_json(out / "ENVIRONMENT_ACCEPTANCE.json", {"passed": False,
                "failure_classes": ["SSE_or_prebody_observer_setup_failed"], "independent_review_required": True})
        except BaseException as evidence_error:
            primary.add_note("setup_evidence_write_error_class=" + type(evidence_error).__name__)
        raise
    recorder = ResourceRecorder(out, slot["label"],
                                workspace="/root" if args.task == "reserves-at-risk-calc" else "/app/workspace")
    import benchmark_executor.executor as module
    from benchflow.contracts import default_rollout_planes
    native_run = module.bf.run
    async def observed_run(config):
        assert config.reasoning_effort == "xhigh"
        config.planes = EvidencePlanes(default_rollout_planes(), args.task, out, recorder)
        config.pre_agent_hooks = list(config.pre_agent_hooks or []) + [InputGate(slot, out)]
        return await native_run(config)
    module.bf.run = observed_run
    executor = new_executor(out / "jobs", task_id=args.task, task_root_override=task)
    assert executor.reasoning_effort == "xhigh" and executor.max_parent_iterations_per_step == 60
    rollout = hashlib.sha256(slot["label"].encode()).hexdigest()[:12] + "-" + slot["label"]
    write_json(out / "EXECUTION_RECEIPT.json", {"schema": "Flink-SSE-run-execution-identity-v1",
        "controller_sha256": sha(__file__), "execution_plan_sha256": sha(out / "EXECUTION_PLAN.json"),
        "selected_slot_sha256": hashlib.sha256(json.dumps(slot, sort_keys=True, separators=(",", ":")).encode()).hexdigest(),
        "selected_slot": slot, "rollout_id": rollout, "source_sha256": {key: plan[key] for key in SOURCE_FILES},
        "sse_transport": plan["sse_transport"], "actual_execution_not_validation_relabel": True})
    primary_error = primary_traceback = None
    result = {}
    cleanup_errors = []
    recorder.start()
    try:
        result = executor.run(task_id=args.task, condition="method-skill", method_id="skillopt", skill_bundle=bundle,
                              stage=f"frozen-xhigh-{args.split}-r{args.trial:02d}", rollout_id=rollout).to_dict()
        try:
            result["provider_route_evidence"] = formal_route_evidence(recovery_observer, observer, plan)
            result["sse_transport_evidence"] = formal_sse_route_evidence(sse, observer, plan)
        except Exception as route_error:
            result["provider_route_evidence"] = {"passed": False, "error_class": type(route_error).__name__}
        write_json(out / "method_result.json", result)
    except BaseException as exc:
        primary_error, primary_traceback = exc, exc.__traceback__
        write_json(out / "WORKER_EXCEPTION.json", safe_exception(exc))
    finally:
        for cleanup in (recorder.stop,):
            try:
                cleanup()
            except BaseException as exc:
                cleanup_errors.append(type(exc).__name__)
    failures = []
    if primary_error is not None:
        failures.append("worker_native_exception_" + type(primary_error).__name__)
    if cleanup_errors:
        failures.extend("cleanup_" + name for name in cleanup_errors)
    def evidence(name):
        try:
            return json.loads((out / name).read_text())
        except Exception:
            failures.append("missing_or_invalid_" + name.replace(".", "_"))
            return {}
    resource = evidence("resource_summary.json")
    stopped = evidence("RESOURCE_STOP.json")
    logs = evidence("gateway-logs/GATEWAY_LOG_RETENTION.json")
    retained = (logs.get("artifact_retention_gate") is True and logs.get("installation_purpose") == "formal-trial"
                and logs.get("retention_helper_sha256") == plan["gateway_log_retention_helper_sha256"])
    exchanges = []
    try:
        paths = list(out.glob("jobs/skillopt/*/trajectory/llm_trajectory.jsonl"))
        assert len(paths) == 1
        exchanges = [json.loads(line) for line in paths[0].read_text().splitlines() if line.strip()]
    except Exception:
        failures.append("missing_or_invalid_native_LLM_trajectory")
    callbacks = native_callback_gate(exchanges)
    recovery = recovery_terminal_gate(recovery_observer, observer, expected_model_sends=len(exchanges))
    sse_gate = sse_terminal_evidence(sse, observer, exchanges)
    for cleanup in (sse.uninstall, recovery_observer.uninstall, observer.uninstall):
        try:
            cleanup()
        except BaseException as exc:
            cleanup_errors.append(type(exc).__name__)
            failures.append("cleanup_" + type(exc).__name__)
    frozen = frozen_install_terminal_gate(out, plan)
    write_json(out / "SSE_TRANSPORT_GATE.json", sse_gate)
    write_json(out / "NATIVE_CALLBACK_GATE.json", callbacks)
    write_json(out / "PREBODY_RECOVERY_GATE.json", recovery)
    failures.extend(callbacks["failure_classes"] + recovery["failure_classes"] + frozen["failure_classes"] + sse_gate["failure_classes"])
    gates = {
        "frozen_skill_changed": skill_hash(bundle) == plan["tasks"][args.task]["frozen_skill_sha256"],
        "native_execution_incomplete": bool(result.get("execution_ok") and result.get("comparable")),
        "resource_evidence_invalid": resource_gates_passed(resource),
        "gateway_logs_not_retained": retained,
        "resource_stop_evidence_invalid": bool(stopped.get("background_thread_stopped_before_container_stop")
            and stopped.get("final_live_probe_complete") and stopped.get("final_live_containers") == 1),
        "output_export_missing": (out / "OUTPUT_EXPORT.json").exists(),
        "backend_route_evidence_invalid": result.get("provider_route_evidence", {}).get("passed") is True,
        "SSE_installation_evidence_invalid": result.get("sse_transport_evidence", {}).get("installation_identity_verified") is True,
    }
    failures.extend(name for name, passed in gates.items() if not passed)
    accepted = not failures
    write_json(out / "ENVIRONMENT_ACCEPTANCE.json", {"passed": accepted, "resources": resource,
               "gateway_logs_retained": retained, "native_callback_gate": callbacks,
               "prebody_recovery_gate": recovery, "sse_transport_gate": sse_gate, "frozen_agent_install_gate": frozen,
               "failure_classes": sorted(set(failures)), "cleanup_error_classes": cleanup_errors,
               "independent_review_required": True, "probe_errors_require_review": resource.get("probe_errors")})
    if primary_error is not None:
        raise primary_error.with_traceback(primary_traceback)
    if not accepted:
        raise RuntimeError("Formal trial needs environment review; preserve score and halt")


def refresh(row):
    out = runpath(row["task"], row["split"], row["trial"])
    row["output"] = str(out)
    row["progress"] = {"phase": "building_or_installing"}
    acp = next(out.glob("jobs/skillopt/*/trajectory/acp_trajectory.jsonl"), None)
    if acp:
        row["progress"]["acp_events"] = sum(1 for _ in acp.open())
        row["progress"]["last_acp_update_unix"] = acp.stat().st_mtime
    llm = next(out.glob("jobs/skillopt/*/trajectory/llm_trajectory.jsonl"), None)
    if llm and llm.stat().st_size:
        row["progress"].update(phase="model_running", last_model_update_unix=llm.stat().st_mtime)
        if not row.get("actual_xhigh_verified"):
            with llm.open() as h:
                r = json.loads(h.readline())
            row["actual_xhigh_verified"] = bool(r.get("request", {}).get("body", {}).get("reasoning_effort") == "xhigh"
                                                      and r.get("response", {}).get("status_code") == 200)
    if (out / "OUTPUT_EXPORT.json").exists():
        row["progress"]["phase"] = "verifying_or_exporting"


def supervise():
    prepared = json.loads((BATCH / "plan.json").read_text())
    assert_execution_approval("flink-query", prepared)
    lock = (BATCH / "supervisor.lock").open("w")
    fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
    (BATCH / "supervisor.pid").write_text(str(os.getpid()))
    provider = json.loads((BATCH / "PROVIDER_PREFLIGHT.json").read_text())
    plan = json.loads((BATCH / "plan.json").read_text())
    assert provider["passed"] and provider["validation_controller_sha256"] == plan["controller_sha256"] == sha(__file__)
    assert provider["network_environment"] == plan["network_environment"]
    statepath = BATCH / "status.json"
    state = json.loads(statepath.read_text())
    assert not any(r["status"] == "running" for r in state["trials"]), "Manual recovery required for prior live slots"
    state["phase"] = "running"
    for row in state["trials"]:
        if row["status"] == "completed_pending_independent_audit":
            continue
        if row["status"] != "pending":
            raise RuntimeError("Previous unhealthy trial requires explicit recovery, never score-based replacement")
        task_order = list(TASKS)
        for prior in task_order[:task_order.index(row["task"])]:
            publication = BATCH / f"PUBLICATION_VERIFIED_{prior}.json"
            if not publication.exists() or not json.loads(publication.read_text()).get("remote_files_verified"):
                state.update(phase="awaiting_prior_task_audit_and_upload", waiting_for_task=prior, active=0, updated_at=now())
                write_json(statepath, state)
                return
        preflight = BATCH / f"AGENT_PREFLIGHT_{row['task']}.json"
        review = json.loads(preflight.read_text()) if preflight.exists() else {}
        if not (review.get("requirements_reviewed") and (review.get("ready") or review.get("ready_for_formal_execution"))):
            state.update(phase="awaiting_task_agent_preflight", waiting_for_task=row["task"], active=0, updated_at=now())
            write_json(statepath, state)
            return
        audit = BATCH / "AUDIT.json"
        if audit.exists() and json.loads(audit.read_text()).get("blocking_findings"):
            state["phase"] = "needs_review"
            write_json(statepath, state)
            return
        assert_execution_approval(row["task"], plan)
        cap = json.loads(command(["docker", "info", "--format", '{"cpus":{{.NCPU}},"memory_bytes":{{.MemTotal}}}']))
        assert cap["cpus"] >= 4 and cap["memory_bytes"] >= 6 * 1024**3 and shutil.disk_usage(BATCH).free > 15 * 1024**3
        slot = next(e for e in json.loads((BATCH / "plan.json").read_text())["tasks"][row["task"]]["slots"]
                    if e["split"] == row["split"] and e["trial"] == row["trial"])
        attempt = slot.get("attempt", 1)
        suffix = f"-a{attempt:02d}" if attempt > 1 else ""
        logfile = BATCH / f"{row['task']}-{row['split']}-r{row['trial']:02d}{suffix}.log"
        with logfile.open("ab") as handle:
            process = subprocess.Popen([str(PYTHON), str(Path(__file__).resolve()), "--worker", "--task", row["task"],
                    "--split", row["split"], "--trial", str(row["trial"])], cwd=ROOT,
                    stdout=handle, stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL, start_new_session=True)
        row.update(status="running", pid=process.pid, started_at=now(), log=str(logfile))
        state["active"] = 1
        print(f"[{now()}] Started {row['task']}/{row['split']}/r{row['trial']:02d} pid={process.pid}", flush=True)
        while process.poll() is None:
            refresh(row)
            state["updated_at"] = now()
            write_json(statepath, state)
            time.sleep(20)
        refresh(row)
        out = Path(row["output"])
        row.update(exit_code=process.returncode, ended_at=now())
        result = out / "method_result.json"
        if result.exists():
            data = json.loads(result.read_text())
            row["result"] = {k: data.get(k) for k in ("reward", "agent_iterations", "provider_requests", "execution_ok", "comparable", "termination_reason")}
        gatepath = ROOT / "skill-repair-benchmark/.agents/skills/benchflow-experiment-review/scripts/validate_run_artifacts.py"
        gate = subprocess.run([str(PYTHON), str(gatepath), str(out / "jobs"), "--json"], capture_output=True, text=True)
        write_json(out / "ARTIFACT_GATE.json", {"exit_code": gate.returncode, "report": json.loads(gate.stdout) if gate.stdout.strip() else None})
        environment_gate = out / "ENVIRONMENT_ACCEPTANCE.json"
        environment_passed = environment_gate.exists() and json.loads(environment_gate.read_text()).get("passed") is True
        ok = process.returncode == 0 and gate.returncode == 0 and row.get("actual_xhigh_verified") and environment_passed
        row["status"] = "completed_pending_independent_audit" if ok else "needs_review"
        state.update(active=0, completed=sum(r["status"] == "completed_pending_independent_audit" for r in state["trials"]), updated_at=now())
        if not ok:
            state["phase"] = "needs_review"
            write_json(statepath, state)
            return
        write_json(statepath, state)
    state["phase"] = "completed_pending_independent_audit"
    write_json(statepath, state)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--prepare", action="store_true")
    parser.add_argument("--probe", action="store_true")
    parser.add_argument("--worker", action="store_true")
    parser.add_argument("--task", choices=list(TASKS))
    parser.add_argument("--split")
    parser.add_argument("--trial", type=int, choices=[1, 2, 3])
    args = parser.parse_args()
    if args.prepare:
        prepare()
    elif args.probe:
        asyncio.run(probe())
    elif args.worker:
        assert args.task and args.split in TASKS[args.task] and args.trial
        worker(args)
    else:
        supervise()
