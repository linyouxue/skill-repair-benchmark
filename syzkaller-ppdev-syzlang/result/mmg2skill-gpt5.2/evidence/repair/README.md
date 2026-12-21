# MMG2Skill 五轮修复证据

本目录保存 [MMG2Skill 冻结 Skill](../../README.md) 的五轮原生 Analyzer/Refiner 修复证据。修复从 [group_00 公开诊断材料](../initial/combined-observations) 起步，每轮在训练组 `group_00` 联跑一次后形成下一轮候选；按“训练正确数最高、同分取最早轮”冻结第 1 轮，包摘要 `sha256:fd7cedfb34e2f5ea2bc51a92db0c9b314d1644c31b9505019c77983894241310`。

| 轮次 | 基础包摘要 | 候选包摘要 | 分析请求 | 精炼请求 | 训练成绩 | 证据 |
|---:|---|---|---:|---:|---:|---|
| 1 | `sha256:6e275da53d800a7da5d2373e642cdbaa6cffcd3d8a8ff48ba6947af54626b734` | `sha256:fd7cedfb34e2f5ea2bc51a92db0c9b314d1644c31b9505019c77983894241310` | 5 | 1 | 102/105 | [round_01](round_01/) |
| 2 | `sha256:fd7cedfb34e2f5ea2bc51a92db0c9b314d1644c31b9505019c77983894241310` | `sha256:f7de23150cb7086f69197200bb5c98d1cc0fd86622c2aa0f4bb94743ff12b82e` | 4 | 1 | 38/105 | [round_02](round_02/) |
| 3 | `sha256:f7de23150cb7086f69197200bb5c98d1cc0fd86622c2aa0f4bb94743ff12b82e` | `sha256:b63902397dd6fd144f3038c06b2534a03bdf5b77b97e86b627c8fcd4ffde7497` | 4 | 1 | 0/105 | [round_03](round_03/) |
| 4 | `sha256:b63902397dd6fd144f3038c06b2534a03bdf5b77b97e86b627c8fcd4ffde7497` | `sha256:f5a4bc531a37cddb995fe6a7123be61e5b82fea3584027a3b3a3925ba3568a2f` | 4 | 1 | 101/105 | [round_04](round_04/) |
| 5 | `sha256:f5a4bc531a37cddb995fe6a7123be61e5b82fea3584027a3b3a3925ba3568a2f` | `sha256:39a25913d37a1446addcad615746981a4ce8572bd761937bb9226ac38d3fbe54` | 4 | 1 | 0/105 | [round_05](round_05/) |

每轮目录包含：

- `skills/`：该轮完整三份候选 Skill 快照；
- `candidate_manifest.json`：候选文件哈希、基础/候选包摘要与更新清单；
- `diff-from-previous.patch`、`diff-from-seed.patch`：与上一轮及原始 Skill 的精确 diff；
- `input.json`、`repair.json`：诊断输入与原生修复记录；
- `request-audit.jsonl`：逐次请求/响应元数据（`model=gpt-5.2`、`reasoning_effort=xhigh`、`max_completion_tokens=128000`、响应模型 `gpt-5.2-2025-12-11`、`finish_reason=stop`）；
- `session-events.jsonl.xz`：原始原生会话事件，保留完整请求与响应 JSON body。

**模型与推理强度**：五轮共 26 次模型调用（Analyzer 21 次、Refiner 5 次）。所有请求均为 `gpt-5.2` / `xhigh`，所有响应回显 `reasoning_effort=xhigh`，未触及 128000 输出上限。

**证据格式说明**：

- MMG2Skill 原生管线不是 git 工作流，因此不提供 `repair-repo.bundle`；轮间连续性由 `base_bundle_sha256` / `skill_bundle_sha256` 哈希链、候选快照、`candidate_manifest.json` 和 diff 保证，详见 [continuity.json](continuity.json) 与 [manifest.json](manifest.json)。
- 原生请求/响应 JSON body 已完整保留在 `session-events.jsonl.xz`；底层 HTTP 传输的原始状态行与响应头未留存，`request-audit.jsonl` 仅记录实际发送标记（`dispatched=true`）与响应元数据。该传输层缺口如实说明，不补写、不伪造。
- 全部路径已清理为本地上传所需的公开相对路径，不含私有服务地址、凭据或账户目录。
