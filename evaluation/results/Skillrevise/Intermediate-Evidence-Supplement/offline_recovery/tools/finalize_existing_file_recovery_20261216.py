"""Record only supported original-file closure; keep unverified cases open."""
import collections,hashlib,json,os
from pathlib import Path
R=Path(__file__).resolve().parents[1];E=R/'results/Intermediate-Evidence-Supplement'
if os.name=='nt':E=Path('\\\\?\\'+str(E))
read=lambda p:json.loads(p.read_text(encoding='utf8'))
def save(p,obj):p.write_text(json.dumps(obj,ensure_ascii=False,indent=2)+'\n',encoding='utf8')
doc=read(E/'delivery_index.json');registry=read(E/'notice110_recovery_registry.json')
run='suricata-custom-exfil-bundle-1-published-original-revi-776d8f2797b9'
r=next(r for r in doc['runs'] if r['run']==run and r['block']=='Opus47-Extension13')
source=read(E/r['nonexecuting_terminal_extraction'])
matches=[m for m in source['saved_file_display_matches'] if m['original_path']=='/root/local.rules' and m['saved_path']=='verifier/local.rules']
assert len(matches)==1
message=(E/r['original_task_message']).read_text(encoding='utf8');assert 'update `/root/local.rules`' in message
closure=dict(run=run,required_output='/root/local.rules',original_task_message=r['original_task_message'],task_message_sha256=hashlib.sha256(message.encode()).hexdigest(),file=matches[0],original_outcome=r['outcome'],status='original_required_delivery_file_recovered',reason='Task asks to update this rules file. Complete successful final cat display matches same-run archived verifier/local.rules text; the exact saved file bytes and hash are retained. No rerun or new score.',limit='Closes only this original delivery-file recovery gap; it is not a new correctness assessment or proof of changes to other files.')
save(E/'existing_file_delivery_closures_20261216.json',[closure])
row=next(r for r in registry['runs'] if r['run']==run)
row.setdefault('previous_recovery_status',row['status']);row['status']=closure['status'];row['closure']='existing_file_delivery_closures_20261216.json';row['next_action']='No rerun needed to recover the required rules file; retain original scoring and archived trace.'
registry['counts']=dict(collections.Counter(r['status'] for r in registry['runs']));registry['latest_existing_file_extraction']='notice110_existing_file_additions_20261216.json'
registry['fully_complete']=False;save(E/'notice110_recovery_registry.json',registry)
stats=read(E/'saved_terminal_extraction_20261216.json');identity=read(E/'saved_round_identity_recovery_20261216.json');coverage=read(E/'notice110_existing_file_additions_20261216.json')
status=read(E/'notice_fulfilment_status.json');status.update(notice_fully_complete=False,latest_nonexecuting_extraction='saved_terminal_extraction_20261216.json',latest_round_identity='saved_round_identity_recovery_20261216.json',original_delivery_file_closures='existing_file_delivery_closures_20261216.json');save(E/'notice_fulfilment_status.json',status)
lines=['# 已有文件直接补齐进展 · 2026-12-16','', '本轮只读取历史文件、解析轨迹及校验对应关系。模型调用0、历史程序执行0、评分调用0；没有把新复现文件当成原实验文件。','', '| 补充项 | 数量 |','| --- | ---: |']
labels={'runs':'含新增提取索引的执行记录行','events':'终端请求/回复证据对','python_sources':'惰性保存的Python命令源码','literal_writes':'可静态提取的写文件字面量（包括未执行成功的提案）','successful_literal_writes':'对应终端返回成功的字面量写入','complete_cat_displays':'完整成功cat展示','saved_file_display_matches':'同次保存文件与终端展示的文本匹配'}
lines += [f'| {labels[k]} | {v} |' for k,v in stats['counts'].items()]
lines += ['',f"110项旧登记中，{coverage['with_new_terminal_extraction']}项取得了新的直接提取证据。这不表示这些项全部关闭。",'', '## 本轮明确关闭的文件缺口','',f'`{run}`：找回原始 `/root/local.rules`。任务原文只要求更新这一规则文件；末次成功cat完整展示与同次归档 `verifier/local.rules` 一致。原文件SHA256为 `{matches[0]["saved_sha256"]}`，归档位置、原始评分与工具调用编号见 `existing_file_delivery_closures_20261216.json`。不需要为补这个文件重跑模型。','', '## 逐轮、分数与执行关联','',f"原始报告中{identity['recovered_from_saved_results']}条缺失或误取为目录名的执行编号，现已读取其明确引用的保存结果/选版文件补回。395行逐轮记录中，{identity['linked_rows']}行已关联正式记录或既有归档候选（新增{identity['unique_additional_archive_records']}份归档候选索引）。其中2条制造代码归一化记录复用同一个历史GPT-5.2输入，选版原件reward为null、方法元数据为0.0；原样保留不一致，仅绑定身份，不认证有效原分数，也不算两个独立运行。候选提案不等于同轮已执行版本；轮次行数不是独立实验数量。",'', '## 110项当前状态','', '| 状态 | 条数 |','| --- | ---: |']
lines += [f'| `{k}` | {v} |' for k,v in sorted(registry['counts'].items())]
lines += ['', '31项仍阻塞、59项独立执行/快照/补丁材料仍需逐文件核验，不直接改成“已完成”。其余已找回评分、明确原交付缺失或原评分未完成的记录分别保留真实事实。','', '## 文件入口','', '- `saved_terminal_extraction_20261216.json`：每条提取的索引。','- `notice110_existing_file_additions_20261216.json`：110项的新增证据覆盖。','- `saved_round_identity_recovery_20261216.json`：逐轮执行编号和既有归档候选对应。','- `round_crosswalk.json` / `round_crosswalk.csv`：更新后的逐轮对照。','- 各执行的 `saved_terminal_evidence/index.json`：调用编号、轨迹行号、原件/脱敏哈希及文本匹配依据。','', '后续继续优先读取文件。这里只把有单任务交付约定与同次原件相互印证的缺口关闭，不因源码能解析、命令退出0或文件存在就认证整个任务。','']
lines += ['## 既有候选的完整保存输入','',f"已直接整理{identity['complete_saved_skill_packages']}个历史候选执行的完整保存Skill输入包，共{identity['saved_skill_files']}个文件，包含当时保存的脚本和附件，见 `archived_round_inputs/`。每包的路径、压缩包哈希和逐成员原件/脱敏哈希列在对应 `archived_round_records/` 记录的 `saved_skill_package`。这是保存输入的副本，不单独证明模型原生加载或实际遵循了这些内容；没有重新生成Skill或重新执行任务。",'']
(E/'existing_file_recovery_20261216.md').write_text('\n'.join(lines),encoding='utf8')
summary=['# 110项补档：逐执行恢复登记','', '当前状态已加入2026-12-16的纯文件提取核对。110是证据义务数，不是110道题。r1–r4是重叠恢复尝试。','', '| 当前状态 | 条数 |','| --- | ---: |']+[f'| `{k}` | {v} |' for k,v in sorted(registry['counts'].items())]+['','详见 `existing_file_recovery_20261216.md` 与 `notice110_recovery_registry.json`。原始评分及选版不变；快照/独立执行结果不冒充原始终态产物。','']
(E/'notice110_recovery_summary.md').write_text('\n'.join(summary),encoding='utf8')
print('Closed one original delivery-file gap; current blocked',registry['counts']['blocked_or_partial'],'original outcomes unchanged')
for name in ['finalize_existing_file_recovery_20261216.py','validate_existing_file_recovery_20261216.py']:
 (E/'offline_recovery/tools'/name).write_bytes((R/'scripts'/name).read_bytes())
(E/'offline_recovery/tools/test_saved_terminal_extraction.py').write_bytes((R/'tests/test_saved_terminal_extraction.py').read_bytes())
