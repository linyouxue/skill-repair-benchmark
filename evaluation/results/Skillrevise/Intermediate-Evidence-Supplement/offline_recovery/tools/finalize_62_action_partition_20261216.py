"""Package saved information only and partition 62 old evidence gaps; never execute it."""
import ast, collections, csv, hashlib, io, json, re
from pathlib import Path
import publish_meeting_results as clean

D = Path('/mnt/d/project/skillrevise-handoff-experiments')
E = D / 'results/Intermediate-Evidence-Supplement'
read = lambda p: json.loads(p.read_text())
sha = lambda b: hashlib.sha256(b).hexdigest()
for env in [D/'.env.unified.local', Path('/home/eraser/skillrevise-handoff-experiments/.env.unified.local')]:
    if env.exists():
        for line in env.read_text().splitlines():
            if '=' not in line or line.lstrip().startswith('#'): continue
            key, value = line.split('=', 1); value = value.strip().strip('"\'')
            if re.search('KEY|TOKEN|SECRET|PASSWORD', key) and len(value)>12 and not value.startswith(('$','<')): clean.secrets.add(value)

def put(path, raw):
    content = clean.clean(raw)
    path.parent.mkdir(parents=True, exist_ok=True); path.write_bytes(content)
    return dict(path=path.relative_to(E).as_posix(), sha256=sha(content), bytes=len(content), source_sha256=sha(raw))

def save(path, obj): return put(path, (json.dumps(obj, ensure_ascii=False, indent=2)+'\n').encode())

ready = {}
for name, key in [('ready_without_new_execution_20261216.json','ready_records'), ('static_source_reconstructions_20261216.json','records'), ('static_build_patch_reconstructions_20261216.json','records'), ('static_organization_layouts_20261216.json','records')]:
    for record in read(E/name)[key]:
        assert record['run'] not in ready
        ready[record['run']] = dict(index=name, record=record)
record=read(E/'static_d3_assembly_20261216.json');ready[record['run']]=dict(index='static_d3_assembly_20261216.json', record=record)
assert len(ready)==36
rows={r['run']:r for r in read(E/'delivery_index.json')['runs'] if r['block']!='Archive'}
scans={sha(s['source'].encode()):s for s in read(D/'.cache/delivery-review/scan.private.json')}
pending=[r for r in read(E/'notice110_recovery_registry.json')['runs'] if r['status'] in ['historical_program_attempts_completed','patches_applied_to_pinned_image_project','editor_states_materialized_independent_snapshot','blocked_or_partial']]
assert len(pending)==62
records=[]
outputs={
 'manufacturing-equipment-maintenance':'运行已保存 solve_reflow.py，收集五份输出 JSON；不重新诊断修复',
 'dialogue-parser':'运行已保存解析程序及固定输入/测试，导出代码与分项结果',
 'adaptive-cruise-control':'运行保存的控制器/仿真程序，导出 CSV；评分器生成的数据不得称为旧 Agent 原件',
 'paratransit-routing':'运行保存的路径规划程序，收集规划输出',
 'tictoc-unnecessary-abort-detection':'运行保存的检测程序，导出 unnecessary_aborts.json',
 'energy-unit-commitment':'运行保存的优化程序，收集优化输出及求解状态',
 'jpg-ocr-stat':'运行保存的 OCR/Excel 程序，导出完整 Excel；仅缓存不算交付',
 'drone-planning-control':'运行保存的规划控制程序，收集输出及检查结果',
 'lab-unit-harmonization':'运行保存的换算/归一化程序，导出结果文件',
 'fix-druid-loophole-cve':'重建保存补丁对应的 JAR 并执行检查，保留完整构建日志',
 'manufacturing-codebook-normalization':'运行保存的归一化程序，收集结果文件',
 'software-dependency-audit':'运行保存的审计程序，导出报告及逐项结果',
 'xlsx-recover-data':'运行保存的恢复程序，导出可读取工作簿及检查结果',
 'energy-ac-optimal-power-flow':'运行保存的潮流优化程序，收集解及求解状态',
 'pptx-reference-formatting':'运行保存的文稿修改程序，导出 PPTX 并检查内容',
 'bike-rebalance':'运行保存的再平衡程序，导出调度文件',
 'quantum-numerical-simulation':'运行保存的数值程序，收集输出及检查结果',
 'simpo-code-reproduction':'运行保存的代码/固定检查流程，保留输出及环境限制',
}
for old in pending:
    run=old['run']; r=rows[run]; s=scans[r['source_key']]
    item=dict(run=run, task=r['task'], block=r['block'], condition=r['condition'], old_evidence_status=old['status'], original_outcome=r['outcome'], original_evidence_gap_not_retroactively_closed=True)
    item['saved_evidence_links']={k:r[k] for k in ['acp_trajectory.jsonl','llm_trajectory.jsonl','editor_recovery','terminal_write_and_read_index','run_configuration'] if k in r}
    item['original_scoring_and_patch_references']=[f for f in r['files'] if f['kind']!='input_or_reference']
    if run in ready:
        rec=ready[run]['record'];item.update(action_class='no_new_execution', completion='ready', new_action_required=False, material_index=ready[run]['index'], provenance_kind=rec['provenance_kind'], files=rec['files'])
    else:
        folder=E/'Saved-Reexecution-Inputs'/r['block']/run; files=[]; requests=[]
        for line, tid, tool, arg in s.get('tools',[]):
            if tool not in ['terminal','file_editor']: continue
            requests.append(dict(line=line,call_id=tid,tool=tool,arguments=arg))
            if tool=='file_editor' and arg.get('command')=='create' and isinstance(arg.get('file_text'),str):
                raw=arg['file_text'].encode(); suffix=Path(arg.get('path','source.txt')).suffix
                f=put(folder/'literal_created_sources'/(f'{line:05d}-'+sha(tid.encode())[:10]+suffix), raw)
                f.update(original_path=arg.get('path'), call_id=tid, tool_line=line, redacted='***REDACTED***' in raw.decode())
                if suffix=='.py':
                    try: ast.parse(raw.decode());f['syntax']='AST parsed only, never executed'
                    except SyntaxError:f['syntax']='historical source not parseable'
                files.append(f)
        files.append(save(folder/'saved_tool_requests.json',dict(run=run,requests=requests,scope='Inert saved requests; not executed, not proof of final filesystem.')))
        item['newly_extracted_saved_inputs']=files
        if run.endswith('58863226efaa'):
            assert any('***REDACTED***' in json.dumps(x) for x in requests), 'Missing redaction evidence'
            item.update(action_class='model_rollout',completion='pending',new_action_required=True,reason='关键 Scala Tokenizer 源码含 ***REDACTED*** 占位，不能从记录猜写；需要冻结最终 Skill 的独立模型 rollout，保留新旧结果。', next_action='仅对该执行对应的冻结 Skill 重跑模型任务；无需重跑全部诊断修复。')
        else:
            assert r['task'] in outputs
            item.update(action_class='saved_program_build_or_verifier',completion='pending',new_action_required=True,reason='保存的源码、命令或补丁可直接用于独立复现；当前仍缺完整可交付产物/构建或检查证据。', next_action=outputs[r['task']], model_rediagnosis_required=False, success_not_guaranteed=True)
    records.append(item)
counts=dict(collections.Counter(r['action_class'] for r in records));assert counts=={'no_new_execution':36,'saved_program_build_or_verifier':25,'model_rollout':1},counts
for r in records:
    for f in r.get('files',[])+r.get('newly_extracted_saved_inputs',[]):
        b=(E/f['path']).read_bytes();assert len(b)==f['bytes'] and sha(b)==f['sha256']
out=dict(date='2026-12-16', original_gap_rows=62, action_counts=counts, ready_without_new_execution=36, pending_new_executions=26, model_calls_this_pass=0,task_program_executions_this_pass=0,scoring_calls_this_pass=0, scope='Operational partition for supplemental deliverables, not retrospective certification of historical original bytes. Existing independent outputs and static reconstructions are labeled; historical outcomes remain unchanged.',records=records)
save(E/'remaining62_action_matrix_20261216.json',out)
buf=io.StringIO(); w=csv.DictWriter(buf,fieldnames=['run','task','block','action_class','completion','material_index','next_action']);w.writeheader();w.writerows({k:r.get(k,'') for k in w.fieldnames} for r in records);put(E/'remaining62_action_matrix_20261216.csv',buf.getvalue().encode('utf-8-sig'))
text='''# 62 条缺口：明确补齐结果与后续执行清单

本清单替代“62条都待验收”的笼统说法。单位是执行证据条目，不是独立任务。

|处理方式|数量|现在状态|
|---|---:|---|
|不再运行模型、任务程序或评分器|36|已整理完成，见 Ready-Without-New-Execution/|
|重执行已保存程序、构建或评分流程|25|待执行；无需重新调用模型诊断修复|
|需要冻结 Skill 的模型 rollout|1|Scala 关键源码被脱敏，无法完整静态恢复|
|合计|62|36已补好，26需要新增执行|

36条由：已有独立输出17条、已有补丁工作树8条、静态源码还原5条、静态构建补丁还原3条、D3网页静态组装1条、保存分类布局恢复2条组成。未新运行模型、任务程序、浏览器、构建或评分器。分类布局保持原记录，100份版本化公开PDF输入及3份办公文件已在D盘组成两棵完整本地目录；Git中保存分类目录及逐文件URL/哈希，不重复上传100份输入论文。

25条与1条的所有可直接读取的源码、原命令、补丁/评分路径和轨迹索引也已整理，见 Saved-Reexecution-Inputs/ 及 JSON 中 saved_evidence_links。程序请求均为惰性文本，没有自动执行。其中制造维护 d97ac7eb3681 的完整 solve_reflow.py 已单独提取。

这些是明确标注的补充交付/独立复现材料，不伪称为旧容器原字节，不改写历史成绩。25条重执行的成功与否尚未预设；出现新增环境失败应单列处理，不能伪造成功。Scala仅需最终冻结Skill的独立rollout，不是重新跑全套诊断。

逐条精确对应见 remaining62_action_matrix_20261216.csv / .json。旧的62条历史原件缺口记录保留作溯源，不再作为待补跑数量。
'''
put(E/'remaining62_action_plan_20261216.md',text.encode())
status=read(E/'notice_fulfilment_status.json');status['latest_operational_action_partition']=dict(index='remaining62_action_matrix_20261216.json',counts=counts,ready=36,pending_execution=26);save(E/'notice_fulfilment_status.json',status)
readme=(E/'README.md').read_text();heading='## 最新执行清单：36条无需再执行已补齐，25条程序重执行，1条模型补跑\n\n逐条对应以 [明确补齐清单](remaining62_action_plan_20261216.md) 和 [62条执行分流](remaining62_action_matrix_20261216.csv) 为准。无需重跑的36条已输出至 `Ready-Without-New-Execution/`；另26条所能读取的源码、命令及索引也已整理，不把“原件缺口”继续当作补跑数量。当前没有启动新的实验。历史分数保持不变。\n\n'
if heading not in readme:put(E/'README.md',readme.replace('# SkillRevise 中间过程补充材料\n','# SkillRevise 中间过程补充材料\n\n'+heading,1).encode())
put(E/'offline_recovery/tools/finalize_62_action_partition_20261216.py',Path(__file__).read_bytes())
put(E/'offline_recovery/tools/validate_62_action_partition_20261216.py', (Path(__file__).parent/'validate_62_action_partition_20261216.py').read_bytes())
summary=E/'notice110_recovery_summary.md'
header='> 最新执行分流：62条历史原件缺口中，36条无需新增执行的补充材料已整理完成，25条需重执行保存的程序/构建/评分，1条需冻结Skill的模型rollout。历史原件状态与新补充交付状态分列，不能继续将62当作补跑数量。详见 remaining62_action_plan_20261216.md。\n\n'
if header not in summary.read_text():put(summary,(header+summary.read_text()).encode())
print(json.dumps(dict(counts=counts,ready_files=sum(len(r.get('files',[])) for r in records),new_saved_input_files=sum(len(r.get('newly_extracted_saved_inputs',[])) for r in records)),ensure_ascii=False))
