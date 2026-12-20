# 模型与部署方核验

历史S0与本轮修复严格分开。历史路由是OpenRouter，见 s0_provenance_audit.md；本轮新调用账本中2883次任务dispatch全部为provider=Tatu、authorized_route=tatu-anthropic/claude-opus-4-7、model=claude-opus-4-7，local_request_id均唯一。启动探针单列1次，同一路由。账本未见新的GPT-5.2或OpenRouter调用。

本轮2856条任务SUCCESS回执均返回claude-opus-4-7；另有1条中断流也已收到该模型字段。启动探针SUCCESS返回同名模型。失败回执无模型字段时保留未知，不填充成功值。24条任务失败回执未暴露provider request/body ID；两条完全无回执的请求亦无提供方ID，详见费用报告。

独立检查43个正式request，reasoning_effort均为null、parent limit=60、stage只含S1–S5。实际Formal parent iterations范围8–60。内部executor alias是litellm/opus47-tatu；每个request保存completion_route_identity，不将内部别名误作最终部署方。

归档formal-code/tatu_meter_v2.py第19行固定endpoint=https://maas.tatucloud.com/v1/messages；第121行拒绝非允许模型及非null effort；第138行记录真实wire SHA256；第147行强制payload.model=claude-opus-4-7；第151行构造唯一Tatu上游请求。completion_worker_v19.py将D/M/P与Formal注入该meter，移除其他提供方环境凭据。所有代码仅作为取证读取，未执行。

成功回执的response_model、body_id及usage提供了Tatu响应身份依据。完整请求正文并未由meter落盘，wire_sha256是摘要，不能单独还原payload或证明所有可见输入。因此路由与已收到的成功响应身份核验PASS；缺回执请求的实际响应模型和完整载荷仍UNVERIFIED。未发现其他模型调用，不声称已用独立网络取证排除任何未记账程序。

证据：analysis_data.json:provider、canonical；evidence_copy/formal-tasks/*/provider_requests.jsonl；evidence_copy/formal-evidence/tatu-generation-probe*.json；evidence_copy/formal-code/tatu_meter_v2.py。
