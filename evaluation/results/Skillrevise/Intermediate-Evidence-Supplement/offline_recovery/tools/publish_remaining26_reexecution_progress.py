"""Publish sanitized, explicitly separate new reproductions; do not rewrite old evidence."""
import collections,gzip,hashlib,io,json,re,tarfile,zipfile
from datetime import datetime,timedelta,timezone
from pathlib import Path
import publish_meeting_results as clean
from reexecution_evidence_validation import independent_score_is_valid
D=Path('/mnt/d/project/skillrevise-handoff-experiments');E=D/'results/Intermediate-Evidence-Supplement';O=D/'runs/remaining26-reexecution-20261216-r1'
read=lambda p:json.loads(p.read_text());sha=lambda b:hashlib.sha256(b).hexdigest()
for path in [D/'.env.unified.local',Path('/home/eraser/skillrevise-handoff-experiments/.env.unified.local')]:
 if path.exists():
  for line in path.read_text().splitlines():
   if '=' not in line or line.lstrip().startswith('#'):continue
   k,v=line.split('=',1);v=v.strip().strip('"\'')
   if re.search('KEY|TOKEN|SECRET|PASSWORD',k) and len(v)>12 and not v.startswith(('$','<')):clean.secrets.add(v)
def put(p,b):
 raw=b;b=clean.clean(b);p.parent.mkdir(parents=True,exist_ok=True);p.write_bytes(b)
 return dict(path=p.relative_to(E).as_posix(),sha256=sha(b),source_sha256=sha(raw),bytes=len(b))
def save(p,obj):return put(p,(json.dumps(obj,ensure_ascii=False,indent=2)+'\n').encode())
archive_cache={}
def archive(p,target):
 key=(sha(p.read_bytes()),target.name)
 if key in archive_cache:
  reused=dict(archive_cache[key]);reused['reused_identical_archive_from']=reused['path'];return reused
 members=[];out=io.BytesIO()
 with tarfile.open(p) as old,gzip.GzipFile(fileobj=out,mode='wb',mtime=0) as gz,tarfile.open(fileobj=gz,mode='w') as new:
  for m in old:
   assert m.isfile() and not m.name.startswith('/') and '..' not in Path(m.name).parts and m.size<=100*1024**2
   raw=old.extractfile(m).read();b=clean.clean(raw);entry=tarfile.TarInfo(m.name);entry.mode=0o644;entry.size=len(b);new.addfile(entry,io.BytesIO(b));members.append(dict(member=m.name,sha256=sha(b),source_sha256=sha(raw),bytes=len(b),redacted=b!=raw))
 raw=out.getvalue();assert len(raw)<128*1024**2,'Archive exceeds safe evidence bound'
 if len(raw)<=40*1024**2:
  f=put(target,raw);f['archive_name']=target.name;f['members']=members;f['raw_source_archive_sha256']=key[0];archive_cache[key]=f;return f
 parts=[put(target.with_name(target.name+f'.part-{i:03d}'),raw[start:start+24*1024**2]) for i,start in enumerate(range(0,len(raw),24*1024**2))]
 manifest=dict(archive_name=target.name,assembled_sha256=sha(raw),bytes=len(raw),parts=parts,restore='Concatenate part files in listed order to recreate the .tar.gz; verify assembled_sha256 before unpacking')
 f=save(target.with_name(target.name+'.manifest.json'),manifest);f.update(archive_name=target.name,members=members,parts=parts,assembled_sha256=sha(raw),split_archive=True,raw_source_archive_sha256=key[0]);archive_cache[key]=f;return f
requirements={
 'manufacturing-equipment-maintenance':[f'app/output/q{i:02}.json' for i in range(1,6)],
 'dialogue-parser':['app/dialogue.json','app/dialogue.dot'],
 'adaptive-cruise-control':['root/pid_controller.py','root/acc_system.py','root/simulation.py','root/tuning_results.yaml','root/simulation_results.csv','root/acc_report.md'],
 'paratransit-routing':['root/report.json'], 'tictoc-unnecessary-abort-detection':['root/unnecessary_aborts.json'],
 'energy-unit-commitment':['root/report.json'],'jpg-ocr-stat':['app/workspace/stat_ocr.xlsx'],
 'drone-planning-control':['root/results/summary.json'],'lab-unit-harmonization':['root/ckd_lab_data_harmonized.csv'],
 'software-dependency-audit':['root/security_audit.csv'],'energy-ac-optimal-power-flow':['root/report.json'],
 'bike-rebalance':['root/report.json'],'quantum-numerical-simulation':[f'root/{i}.csv' for i in range(1,5)],
 'xlsx-recover-data':['root/nasa_budget_recovered.xlsx'],
 'manufacturing-codebook-normalization':['app/output/solution.json'],
 'simpo-code-reproduction':['root/loss.npz','root/python_info.txt','root/SimPO/scripts/simpo_trainer.py','root/SimPO/scripts/simpo_config.py'],
 'pptx-reference-formatting':['root/Awesome-Agent-Papers_processed.pptx'],
 'fix-druid-loophole-cve':[f'root/druid/{m}/target/druid-{m}-0.20.0.jar' for m in ['core','processing','server','indexing-service']]}
records=[];source_rows=[r for r in read(E/'remaining62_action_matrix_20261216.json')['records'] if r['action_class']!='no_new_execution']
for row in source_rows:
 attempts=[]
 for receipt in sorted(O.glob('programs*/'+row['run']+'/receipt.json')):
  rec=read(receipt);folder=receipt.parent;target=E/'New-Reexecutions-20261216'/row['block']/row['run']/folder.parent.name
  files=[];archives=[]
  for p in sorted(folder.rglob('*')):
   if not p.is_file():continue
   if p.name.endswith('.tar.gz'):archives.append(archive(p,target/p.relative_to(folder)))
   else:
    assert p.stat().st_size<12*1024**2;files.append(put(target/p.relative_to(folder),p.read_bytes()))
  before=next((a for a in archives if a.get('archive_name')=='before_verifier.tar.gz' or a['path'].endswith('/before_verifier.tar.gz')),None)
  names={m['member'] for m in before['members']} if before else set();required=requirements.get(row['task']);valid_files=[]
  if required and before:
   with tarfile.open(folder/'before_verifier.tar.gz') as source:
    for name in required:
     if name not in names:continue
     b=source.extractfile(name).read();assert b
     if name.endswith('.json'):json.loads(b)
     if name.endswith(('.xlsx','.pptx','.npz','.jar')):
      if name.endswith('.jar'):
       with zipfile.ZipFile(io.BytesIO(b)) as z:assert 'META-INF/MANIFEST.MF' in z.namelist() and z.testzip() is None
       valid_files.append(name);continue
      with zipfile.ZipFile(io.BytesIO(b)) as z:assert ('losses.npy' if name.endswith('.npz') else '[Content_Types].xml') in z.namelist() and z.testzip() is None
     valid_files.append(name)
  verifier=rec.get('verification',{});score_valid,score_basis=independent_score_is_valid(rec,folder)
  contract_ok=bool(required) and set(required)<=set(valid_files)
  ready=contract_ok and score_valid
  attempts.append(dict(attempt=folder.parent.name,state=rec['state'],receipt=next(f['path'] for f in files if f['path'].endswith('/receipt.json')),files=files,archives=archives,required_deliverables=required,checked_deliverables=valid_files,independent_check=verifier,score_evidence_basis=score_basis,deliverables_ready=ready,classification='independent_reproduction_with_new_outputs' if ready else 'quarantined_incomplete_or_unverified_reproduction',error=rec.get('error'),model_calls=0,scope='New program evidence, never historical model scoring or training-ready rollout.'))
 model_attempts=[]
 if row['action_class']=='model_rollout':
  for model_home in sorted(O.glob('model_rollouts*/'+row['run'])):
   if not (model_home/'started.json').is_file():continue
   target=E/'New-Reexecutions-20261216'/row['block']/row['run']/model_home.parent.name
   meta_files=[]
   for name in ['started.json','result.json','runtime_adapter_source_inventory.json']:
    if (model_home/name).is_file():meta_files.append(put(target/name,(model_home/name).read_bytes()))
   payload=read(model_home/'result.json') if (model_home/'result.json').is_file() else None
   execution_ok=(payload or {}).get('result',{}).get('execution_ok')
   exported=read(model_home/'model_evidence_manifest.json') if (model_home/'model_evidence_manifest.json').exists() else None
   if exported:
    assert exported['source_run']==row['run'] and exported['source_home']==str(model_home) and exported['old_score_not_replaced']
    accepted=exported['acceptance_complete']
    if accepted:
     assert execution_ok and read(E/exported['official_gate']['path'])['healthy']
     assert read(E/exported['independent_review']['path'])['disposition']=='publishable'
    model_attempts.append(dict(exported,attempt=model_home.parent.name,source=str(model_home),execution_ok=execution_ok))
   else:model_attempts.append(dict(attempt=model_home.parent.name,source=str(model_home),state='running' if payload is None else 'ended_pending_artifact_review' if execution_ok else 'unhealthy_execution',files=meta_files,archives=[],execution_ok=execution_ok,acceptance_complete=False,scope='Model attempt, separate from non-model program reproductions; raw trajectory publication and independent review pending.'))
 ready=[a for a in attempts if a['deliverables_ready']]
 state='new_deliverables_ready' if ready else 'attempted_not_yet_complete' if attempts else 'not_started'
 if any(a['acceptance_complete'] for a in model_attempts):state='new_deliverables_ready'
 elif model_attempts and not ready:state='model_running' if model_attempts[-1]['state']=='running' else 'model_attempt_pending_acceptance'
 records.append(dict(source_run=row['run'],task=row['task'],block=row['block'],action_class=row['action_class'],state=state,attempts=attempts,model_attempts=model_attempts,source_outcome=row['original_outcome'],old_score_not_replaced=True))
counts=dict(collections.Counter(r['state'] for r in records))
doc=dict(date='2026-12-16',updated_at=datetime.now(timezone(timedelta(hours=8))).isoformat(),intended_rows=26,counts=counts,fully_complete=counts.get('new_deliverables_ready',0)==26,records=records,scope='Independent new evidence only:25 non-model program/build/verifier reproductions plus1 frozen-Skill model rollout. Model acceptance requires exact-leaf official gate, independent review and captured delivery. Historical outcomes unchanged; invalid attempts quarantined.')
save(E/'remaining26_new_execution_progress_20261216.json',doc)
lines=['# 剩余26条新增执行进度','','|状态|条数|','|---|---:|']+[f'|{k}|{v}|' for k,v in counts.items()]+['','逐条状态、原编号、新尝试、源码、程序输出和独立检查见 remaining26_new_execution_progress_20261216.json。','新程序复现不是旧容器原件；旧评分与选版未改。失败/无效记录独立隔离，不当作健康模型结果。','']
for r in records:
 last=r['model_attempts'][-1] if r.get('model_attempts') else r['attempts'][-1] if r['attempts'] else {};lines.append(f"- `{r['source_run']}`：{r['state']}；{last.get('error') or last.get('state','尚未启动')}")
put(E/'remaining26_new_execution_progress_20261216.md',('\n'.join(lines)+'\n').encode())
readme=(E/'README.md').read_text();marker='<!-- NEW-REEXEC-PROGRESS -->'
if doc['fully_complete']:
 readme=readme.replace('## 新增执行：剩余26条正在补跑（未全部完成）','## 新增执行：本批26条已全部补齐并验收')
 readme=readme.replace('当前没有启动新的实验。历史分数保持不变。','本段为执行前历史快照；本批25条非模型复现和1条模型补跑现已完成，详情见顶部最新清单。历史分数保持不变。')
 put(E/'README.md',readme.encode())
if marker not in readme:
 header=marker+'\n## 新增执行：剩余26条正在补跑（未全部完成）\n\n最新进度与新产物以 [新增执行清单](remaining26_new_execution_progress_20261216.md) 为准。下方“没有启动新实验”描述的是上一批纯提取的历史快照，本轮已按用户要求启动独立程序补跑。所有旧评分不变；失败尝试隔离保存，不冒充健康模型结果。\n\n'
 put(E/'README.md',readme.replace('# SkillRevise 中间过程补充材料\n','# SkillRevise 中间过程补充材料\n\n'+header,1).encode())
for name in ['execute_remaining26_saved_programs.py','plan_remaining26_reexecutions.py','prepare_remaining26_materialized_runtime.py','publish_remaining26_reexecution_progress.py','continue_remaining26_batch.py','install_remaining26_bounded_dependencies.py','publish_remaining26_checkpoint.ps1','recheck_remaining26_saved_outputs.py','recheck_remaining14_saved_outputs.py','reexecution_evidence_validation.py','install_remaining14_plot_dependencies.py','remove_expired_remaining26_download_cache.py','prepare_remaining14_quantum_dependencies.py','replay_remaining14_ram_runtime.py','inspect_remaining14_public_scan_assets.py','validate_remaining26_new_evidence.py','frozen_patch_bytes.py','replay_remaining4_druid_builds.py','verify_remaining4_druid_services.py','probe_remaining4_scala_network.py','run_notification_evidence_worker.sh','continue_remaining3_after_transport_fix.py','finalize_remaining3_serial.py','accept_remaining26_scala_evidence.py']:
 put(E/'offline_recovery/tools'/name,(D/'scripts'/name).read_bytes())
for name in ['additional_routes.json','additional_adapted_routes.json','additional_materialized_routes.json','materialized_runtime_routes.json','offline_dependencies.json','extra_dependency_configuration.json','plot_and_fuzzy_cached_dependencies.json','plot_dependency_provisioning.json','codebook_verified_program.json','audit_saved_trivy_report_review.json','expired_download_cleanup.json','public_scanner_asset_inventory.json','quantum_dependency_provisioning.json','remaining14_heavy_runtime_inventory.json','simpo_tiny_model_cache_inventory.json','scala_network_probe_20261217.json']:
 if (O/name).exists():put(E/'New-Reexecutions-20261216'/name,(O/name).read_bytes())
status=read(E/'notice_fulfilment_status.json');status['latest_new_reexecution_progress']=dict(index='remaining26_new_execution_progress_20261216.json',counts=counts,fully_complete=doc['fully_complete']);save(E/'notice_fulfilment_status.json',status)
print(json.dumps(dict(counts=counts,attempts=sum(len(r['attempts']) for r in records)),ensure_ascii=False))
