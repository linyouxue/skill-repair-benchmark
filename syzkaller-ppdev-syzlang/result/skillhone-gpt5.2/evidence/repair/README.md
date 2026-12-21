# SkillHone 五轮修复过程证据

本目录保留原生 SkillHone 五轮修复（round 1–5）的可核验原件与 sanitized 副本：

- [manifest.json](manifest.json)：五轮提交、种子提交、候选 Skill 包摘要与文件入口。
- [continuity.json](continuity.json)：round 2–5 的 `seed_commit` 均等于上一轮提交，构成单一线性链。
- [repair-repo.bundle](repair-repo.bundle)：原始五轮 git 历史与分支（`skillhone/round-1` 至 `skillhone/round-5`），保留原 commit SHA-1；可按 [repair-repo.readme.md](repair-repo.readme.md) 执行 `git bundle verify` 独立核验。
- `round_01/` … `round_05/`：
  - `input.json`：当轮修复输入与诊断/训练反馈（诊断依据）；
  - `repair.json`：当轮修复记录（分支、seed/commit、候选状态、终止原因等）；
  - `candidate_manifest.json`：候选 Skill 快照文件清单与包摘要；
  - `skills/`：三份候选 Skill 的完整字节快照（已逐一校验哈希，与 manifest 与 git 提交一致）；
  - `diff-from-previous.patch`、`diff-from-seed.patch`：与上一轮和与种子提交的精确 git diff；
  - `request-audit.jsonl`：实际修复过程的逐请求审计（每条均为 `gpt-5.2` / `xhigh`，含请求、响应/错误与终止状态）；
  - `session-events.jsonl.xz`：原始 harness 会话事件（无损 XZ 压缩；含 `request/header` 的 `provider=tatu`、`model=gpt-5.2`、`maxTokens=16384`、`reasoningEffort=xhigh` 配置，以及 assistant/tool 事件）。

## 真实缺口

原始上游 HTTP 请求/响应 JSON body 未被 SkillHone 修复 harness 留存。本目录保留的是原始 harness 会话事件与逐请求审计元数据、输入、候选快照、git 提交与 diff；不伪造或补写原始 HTTP body。

## 核验结果

- 五轮请求审计所有条目均为 `gpt-5.2` / `xhigh`；各轮 `request/header` 配置一致为 `provider=tatu, model=gpt-5.2, maxTokens=16384, reasoningEffort=xhigh`。
- 五轮 `skills/` 快照哈希与 `candidate_manifest.json` 及 git 提交一致；round 1 快照与冻结发布版 `result/skillhone-gpt5.2/skills` 字节一致。
- `git bundle verify repair-repo.bundle` 通过；round 1–5 提交线性连续。
- 冻结第 1 轮 Skill 与全部冻结终评成绩保持原值，未因整改重算或覆盖。
