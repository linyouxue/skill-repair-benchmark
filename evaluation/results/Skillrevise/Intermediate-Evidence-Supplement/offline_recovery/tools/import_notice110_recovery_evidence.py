"""Publish sanitized independent recovery attempts, never substitute historical scores."""
import collections,csv,gzip,hashlib,io,json,re,tarfile
from pathlib import Path
import publish_meeting_results as clean

D=Path('/mnt/d/project/skillrevise-handoff-experiments')
E=D/'results/Intermediate-Evidence-Supplement'
read=lambda p:json.loads(p.read_text())
sha=lambda b:hashlib.sha256(b).hexdigest()
for env in [D/'.env.unified.local',Path('/home/eraser/skillrevise-handoff-experiments/.env.unified.local')]:
 if env.exists():
  for line in env.read_text().splitlines():
   if '=' not in line or line.lstrip().startswith('#'):continue
   key,value=line.split('=',1);value=value.strip().strip('"\'')
   if re.search('KEY|TOKEN|SECRET|PASSWORD',key) and len(value)>12 and not value.startswith(('$','<')):clean.secrets.add(value)

def sanitized(b):
 b=clean.clean(b)
 if re.search(rb'-----BEGIN (?:OPENSSH |RSA )?PRIVATE KEY',b):raise RuntimeError('Private-key marker; publication refused')
 return b

def put(p,b):
 p.parent.mkdir(parents=True,exist_ok=True)
 if not p.exists() or p.read_bytes()!=b:p.write_bytes(b)

def save(p,value):put(p,sanitized(json.dumps(value,ensure_ascii=False,indent=2).encode())+b'\n')

def archive(source,target):
 members=[];buffer=io.BytesIO()
 with gzip.GzipFile(fileobj=buffer,mode='wb',mtime=0) as gz:
  with tarfile.open(fileobj=gz,mode='w') as out,tarfile.open(source) as src:
   for member in src:
    assert member.isfile() and not member.name.startswith('/') and '..' not in Path(member.name).parts and '\\' not in member.name,member.name
    assert member.size<=100*1024**2
    assert Path(member.name).suffix.lower() not in ['.zip','.gz','.tar','.key','.pem','.p12','.pfx','.kdbx'],member.name
    raw=src.extractfile(member).read();published=sanitized(raw)
    row=dict(member=member.name,bytes=len(published),source_sha256=sha(raw),published_sha256=sha(published),redacted=raw!=published)
    members.append(row);entry=tarfile.TarInfo(member.name);entry.size=len(published);entry.mode=0o644;out.addfile(entry,io.BytesIO(published))
 b=buffer.getvalue();assert len(b)<40*1024**2
 put(target,b)
 return dict(path=target.relative_to(E).as_posix(),source_sha256=sha(source.read_bytes()),published_sha256=sha(b),members=members)

plan=read(D/'runs/notice-110-recovery-20261215-r1/plan.json')['tasks'];assert len(plan)==110
rows={r['run']:dict(run=r['run'],block=r['block'],condition=r['condition'],kind=r['kind'],attempts=[]) for r in plan}
all_files=[]
for phase in ['r1','r2','r3','r4']:
 root=D/('runs/notice-110-recovery-20261215-'+phase)
 for receipt in sorted(root.glob('*/receipt.json')):
  r=read(receipt);target=E/'offline_recovery'/phase/receipt.parent.name
  entry=dict(phase=phase,state=r['state'],original_outcome=r['original_outcome'],files=[],archives=[])
  for p in sorted(receipt.parent.iterdir()):
   if not p.is_file():continue
   assert not p.is_symlink()
   if p.name.endswith('.tar.gz'):entry['archives'].append(archive(p,target/p.name));continue
   assert p.stat().st_size<10*1024**2
   raw=p.read_bytes();published=sanitized(raw);out=target/p.name;put(out,published)
   entry['files'].append(dict(path=out.relative_to(E).as_posix(),source_sha256=sha(raw),published_sha256=sha(published),bytes=len(published)))
  entry['receipt']=(target/'receipt.json').relative_to(E).as_posix()
  entry['program_returncodes']=[x['returncode'] for x in r.get('program_attempts',[])]
  entry['new_verifier']=dict(returncode=r.get('verifier_returncode'),tests=r.get('new_test_total'),passed=r.get('new_passed'),scope=r.get('new_verifier_scope'),limit=r.get('verifier_limit'))
  entry['changed_file_count']=len(r.get('changed_files',{}));entry['capture_limits']=r.get('capture_limits',[])
  if r.get('error'):entry['error']=r['error']
  rows[r['run']]['attempts'].append(entry)
 for name in ['plan.json','queue_status.json','executed_queue_source.py','recovery_source_after_dependency_fix.py']:
  p=root/name
  if p.exists():put(E/'offline_recovery'/phase/name,sanitized(p.read_bytes()))

audit=read(D/'docs/audits/notice110_zero_delivery_review.json')
save(E/'original_zero_delivery_review.json',audit)
tools=[]
for name in ['import_notice110_recovery_evidence.py','recover_notice_110_queue.py','notification_artifact_capture.py','recover_published_baseline_verifiers.py','import_original_baseline_verifiers.py','publish_meeting_results.py','replay_notice_google_four.py','continue_notice110_when_safe.py','test_notice_java_capture_fallback.py','diagnose_retained_google_capture.py','diagnose_notice_java_full_capture.py','validate_notice110_recovery_publication.py']:
 p=D/'scripts'/name;raw=p.read_bytes();published=sanitized(raw);out=E/'offline_recovery/tools'/name;put(out,published)
 tools.append(dict(path=out.relative_to(E).as_posix(),source_sha256=sha(raw),published_sha256=sha(published),scope='current adaptation code at publication; executed_queue_source files separately retain saved attempt versions'))
save(E/'offline_recovery/tools/index.json',tools)
google=[]
for label in ['notice-google-full-workspaces-20261215','notice-google-full-workspaces-20261215-r2']:
 root=D/'runs'/label
 if not root.exists():continue
 for p in sorted(root.glob('*/result.json')):
  row=read(p);files=[]
  for source in sorted(p.parent.rglob('*')):
   if not source.is_file() or source.is_symlink():continue
   if source.name not in ['result.json','started.json','image_manifest.json','baseline-failure.json','notification_artifact_capture.py','notification_evidence_replay.py','runtime_adapter_source_inventory.json']:continue
   target=E/'google_workspace_attempts'/label/source.relative_to(root);raw=source.read_bytes();b=sanitized(raw);put(target,b)
   files.append(dict(path=target.relative_to(E).as_posix(),source_sha256=sha(raw),published_sha256=sha(b)))
  google.append(dict(attempt=label,source_run=row['origin']['source_rollout_id'],new_run=row['rollout_id'],result=row['result'],files=files,scope='infrastructure-failed before meaningful model execution; excluded from task capability scores'))
for name in ['notice-java-capture-canary-20261215.json','notice-java-full-capture-canary-20261215.json','notice-retained-google-capture-diagnostic-20261215.json']:
 p=D/'runs'/name
 if p.exists():put(E/'google_workspace_attempts'/name,sanitized(p.read_bytes()))
save(E/'google_workspace_attempts.json',google)
audit_by={r['run']:r for r in audit['runs']}
scored={r['run']:r for r in read(E/'original_baseline_scoring_recovery.json')}
for run,row in rows.items():
 row['original_delivery_review']=audit_by.get(run,{}).get('verdict')
 if run in scored:
  row.update(status='original_itemized_scoring_recovered',evidence='original_baseline_scoring_recovery.json',next_action='none for original scoring; preserve binary outcome separately from weighted reward')
 elif row['kind']=='original_score':
  row.update(status='original_verifier_never_completed',next_action='retain original timeout and partial candidate; do not fabricate a historical score; any replay remains independent')
 elif row['original_delivery_review']=='confirmed_original_no_delivery':
  row.update(status='original_required_item_absence_documented',next_action='retain failed original and exact absence evidence; independent recovery does not turn original failure into success')
 else:
  latest=row['attempts'][-1];row['status']=latest['state']
  row['next_action']={
   'historical_program_attempts_completed':'inspect return codes, captured before-verifier files and each task delivery contract; execution attempt alone is not final-artifact acceptance',
   'editor_states_materialized_independent_snapshot':'compare editor timepoint to subsequent shell edits and original contract; independent snapshot is not certified original terminal state',
   'patches_applied_to_pinned_image_project':'compare all required final project files and archived patch; full workspace reproduction is separate from original execution',
   'blocked_or_partial':'restore exact task/image route or recover unsupported saved writes; never guess terminal commands',
  }.get(latest['state'],'manual evidence review required')
counts=collections.Counter(r['status'] for r in rows.values())
doc=dict(date='2026-12-15',obligations=110,not_unique_tasks=True,counts=dict(counts),fully_complete=False,model_calls_in_offline_recovery=0,
 limits=['All original outcomes, selections and historical verifier scores are unchanged.',
 'r1-r4 overlap the same 110 obligations; do not sum attempt counts as task completion.',
 'Replayed programs use frozen task inputs but current cached dependencies; they are independent reproductions, not original scored files.',
 'before_verifier and after_verifier are separate; grader-created files are not attributed to the agent.',
 'Original baseline scorer files were recovered from pinned public commit 8ba14a7a28962b095b8bdbbe7a1121d830751c50; they were not recreated.',
 'Missing original output and unfinished original grading are legitimate failure evidence, not blanks to overwrite.'],runs=list(rows.values()))
save(E/'notice110_recovery_registry.json',doc)
summary=['# 110项补档：逐执行恢复登记','', '13份原始基线评分已从固定公开提交找回。110是证据义务数，不是110道题；r1–r4是重叠恢复尝试，不累计为任务数。','', '| 当前状态 | 条数 |','| --- | ---: |']
summary += [f'| `{state}` | {count} |' for state,count in sorted(counts.items())]
summary += ['', '完整索引：`notice110_recovery_registry.json`。每项含原执行编号、批次、条件、每次尝试路径、程序返回码、新独立检查结果和下一步。所有失败尝试保留，未按得分挑选。', '', '“程序尝试完成”和“快照已写出”均不等于原始终态交付已验收。原评分与新独立检查分开登记；5条原本缺少必需交付的记录保留失败证据，Flink未完成原评分保留超时事实。四组Google完整工作区的新模型复现另行登记，不能补造原运行终态。','']
put(E/'notice110_recovery_summary.md','\n'.join(summary).encode())
status=read(E/'notice_fulfilment_status.json');status['notice_fully_complete']=False
status['notice110_registry']='notice110_recovery_registry.json';status['original_baseline_itemized_scoring_restored']=13
editor=read(E/'editor_recovery_summary.json')
status['latest_editor_recovery_summary']=editor if not isinstance(editor,list) else dict(rows=len(editor))
save(E/'notice_fulfilment_status.json',status)
print(json.dumps(dict(obligations=len(rows),counts=dict(counts),redactions=clean.redactions),ensure_ascii=False))
