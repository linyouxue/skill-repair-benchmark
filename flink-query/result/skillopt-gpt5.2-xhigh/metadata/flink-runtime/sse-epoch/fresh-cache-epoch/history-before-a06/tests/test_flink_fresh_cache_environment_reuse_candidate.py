"""Zero-network RAM validation only; no real certificate/caches/experiments written."""
from copy import deepcopy
from contextlib import redirect_stdout
from io import StringIO
from pathlib import Path
import socket
import subprocess
from types import SimpleNamespace
import unittest
from unittest.mock import patch
from scripts import certify_flink_fresh_cache_environment_reuse_candidate as m

OLD=m.fixed(m.BASE_PLAN,m.BASE_PLAN_SHA)
NEW=m.base.load(m.D/'PROPOSED_PLAN.json')

class Tests(unittest.TestCase):
 def setUp(self):
  def deny(*a,**k):raise AssertionError('No network or process')
  self.enterContext(patch.object(socket.socket,'connect',deny));self.enterContext(patch.object(socket,'getaddrinfo',deny));self.enterContext(patch.object(subprocess,'Popen',deny))
  # RAM pre-launch cache-state fixture, so later formal runs cannot make code
  # tests inspect a live cache or invert a historical positive. Actual issuer
  # CLI performs the real absent/owned0755empty checks without these patches.
  caches=set(m.slots_and_caches()[1].values());exists=m.os.path.lexists
  self.enterContext(patch.object(m.os.path,'lexists',side_effect=lambda p:False if Path(p) in caches else exists(p)))
 def test_default_dry_no_evidence_native_or_write(self):
  with patch.object(m,'certificate',side_effect=AssertionError('No certificate')),patch.object(m.base,'load',side_effect=AssertionError('No evidence')),patch.object(Path,'mkdir',side_effect=AssertionError('No mkdir')),patch.object(Path,'write_text',side_effect=AssertionError('No write')),redirect_stdout(StringIO()) as output:m.main([])
  value=__import__('json').loads(output.getvalue());self.assertTrue(value['dry_run']);self.assertFalse(value['certificate_written'])
 def test_real_new_plan9_and7actual_inputs_are_readonly_compatible(self):
  slots=m.validate_plan(OLD,NEW);v=m.verify_task_inputs(OLD,NEW,slots)
  self.assertEqual(len(slots),9);self.assertEqual((v['prepared_files_per_slot'],v['core_files_per_slot'],v['frozen_files']),(45,13,26));self.assertEqual(len(v['pending_cache_facts']),7)
  self.assertTrue(all(row['state_at_validation']=='absent' for row in v['pending_cache_facts']));self.assertFalse(v['cache_created_copied_or_seeded_by_issuer'])
 def test_plan_scientific_identity_and_retained_results_drift_rejected(self):
  for field in ('model','reasoning_effort','parent_iteration_limit','frozen_agent_install','provider_route','network_environment'):
   p=deepcopy(NEW);p[field]='different'
   with self.subTest(field=field),self.assertRaises(AssertionError):m.validate_plan(OLD,p)
  for task,index in (('reserves-at-risk-calc',0),('flink-query',0)):
   p=deepcopy(NEW);p['tasks'][task]['slots'][index]['label']='changed'
   with self.assertRaises(AssertionError):m.validate_plan(OLD,p)
 def test_seven_slot_declared_sources_and_cache_aliases_rejected(self):
  for key in ('task_path','label','attempt','prepared_sha256','core_sha256'):
   p=deepcopy(NEW);s=p['tasks']['flink-query']['slots'][2]
   if key in ('prepared_sha256','core_sha256'):s[key][next(iter(s[key]))]='0'*64
   elif key=='attempt':s[key]=6
   else:s[key]='unreviewed'
   with self.subTest(key=key),self.assertRaises(AssertionError):m.validate_plan(OLD,p)
  for value in (True,'/root/.cache/other'):
   p=deepcopy(NEW)
   if value is True:p['fresh_uv_cache_epoch']['native_UV_LINK_MODE_changed']=True
   else:p['fresh_uv_cache_epoch']['container_cache_path']=value
   with self.assertRaises(AssertionError):m.validate_plan(OLD,p)
  p=deepcopy(NEW);p['fresh_uv_cache_epoch']['per_slot'][1]['host_cache']=p['fresh_uv_cache_epoch']['per_slot'][0]['host_cache']
  with self.assertRaises(AssertionError):m.validate_plan(OLD,p)
 def test_actual_prepared_hash_drift_rejected_without_source_write(self):
  slots=m.validate_plan(OLD,NEW);path=Path(slots[2]['task_path'])/'environment/Dockerfile';original=m.sha
  with patch.object(m,'sha',side_effect=lambda p:'0'*64 if Path(p)==path else original(p)):
   with self.assertRaises(AssertionError):m.verify_task_inputs(OLD,NEW,slots)
 def test_nonempty_or_wrong_mode_future_cache_rejected_ram_only(self):
  slots=m.validate_plan(OLD,NEW);_,caches=m.slots_and_caches();target=next(iter(caches.values()));exists=m.os.path.lexists;stat=Path.stat;isdir=Path.is_dir;items=Path.iterdir
  for mode,nonempty in ((0o40700,False),(0o40755,True)):
   with self.subTest(mode=mode,nonempty=nonempty),patch.object(m.os.path,'lexists',side_effect=lambda p:True if Path(p)==target else exists(p)),patch.object(Path,'is_dir',lambda p:True if p==target else isdir(p)),patch.object(Path,'stat',lambda p,*a,**k:SimpleNamespace(st_mode=mode,st_uid=m.os.getuid()) if p==target else stat(p,*a,**k)),patch.object(Path,'iterdir',lambda p:iter([target/'unrelated']) if p==target and nonempty else iter([]) if p==target else items(p)):
    with self.assertRaises(AssertionError):m.verify_task_inputs(OLD,NEW,slots)
 def test_actual77_fresh_control_and_historical14575_are_distinct(self):
  fresh=m.fresh_control_environment();old=m.base.reference_environment()
  self.assertEqual((fresh['actual_control_files'],old['canary_files'],old['install_files']),(77,145,75));self.assertEqual(fresh['execution_plan_sha256'],m.BASE_PLAN_SHA);self.assertNotEqual(fresh['execution_plan_sha256'],m.base.OLD_PLAN)
  self.assertEqual(fresh['execution_utility_controller_sha256'],m.base.OLD_CONTROLLER);self.assertEqual(fresh['validation_controller_sha256'],m.base.NEW_CONTROLLER)
 def test_actual_control_partial_wrong_identity_paid_call_or_bad_cache_rejected(self):
  original=m.base.load
  cases=('passed','exact171','model_calls','utility','plan','image','cleanup','import_network','cache_after','cache_before_mode')
  for case in cases:
   def controlled(path):
    value=original(path)
    if Path(path)==m.CONTROL/'REPORT.json':
     value=deepcopy(value)
     if case=='passed':value['passed']=False
     if case=='exact171':value['exact171_installed']=False
     if case=='model_calls':value['model_calls']=1
     if case=='utility':value['actual_environment_utility_controller_sha256']=m.base.NEW_CONTROLLER
     if case=='plan':value['actual_control_plan_sha256']=m.base.OLD_PLAN
     if case=='image':value['actual_image_id']='wrong'
     if case=='cleanup':value['cleanup_errors']=['SyntheticError']
     if case=='import_network':value['root_and_agent_entrypoint_imports']['agent']['network_attempts']=1
    if case=='cache_after' and Path(path)==m.CONTROL/'CACHE_AFTER.json':value=deepcopy(value);value['complete']=False
    if case=='cache_before_mode' and Path(path)==m.CONTROL/'CACHE_BEFORE.json':value=deepcopy(value);value['cache_root_mode']='0o700'
    return value
   with self.subTest(case=case),patch.object(m.base,'load',side_effect=controlled),self.assertRaises(AssertionError):m.fresh_control_environment()
 def test_independent_review_or_root_adoption_false_rejected(self):
  original=m.fixed
  for target in ('INDEPENDENT_TERMINAL_REVIEW.json','ROOT_ACTUAL_FRESH_CACHE_CONTROL_ADOPTION.json'):
   def controlled(path,pin):
    value=original(path,pin)
    if Path(path).name==target:
     value=deepcopy(value)
     if target.startswith('INDEPENDENT'):value['eligible_for_fresh_cache_environment_evidence']=False
     else:value['root_adopted']=False
    return value
   with patch.object(m,'fixed',side_effect=controlled),self.assertRaises(AssertionError):m.fresh_control_environment()
 def test_distribution_normalization_preserves_versions_and_rejects_duplicates(self):
  self.assertEqual(m.distribution_map([['MarkupSafe','1.0']]),{'markupsafe':'1.0'})
  with self.assertRaises(AssertionError):m.distribution_map([['Some_Pkg','1'],['some-pkg','1']])
 def test_full_actual_certificate_in_RAM_keeps_all_execution_permissions_false(self):
  result=m.certificate(m.D/'PROPOSED_PLAN.json',m.ROOT/'scripts/run_generalization_xhigh_sse_candidate.py')
  self.assertTrue(result['environment_compatible']);self.assertTrue(result['canary_reusable']);self.assertEqual(result['new_model_calls'],0);self.assertEqual(result['new_docker_or_native_or_canary_runs'],0)
  for key in ('formal_ready','formal_execution_approved','publication_approved','root_adopted','SSE_transport_proof_validated_by_this_certificate'):self.assertIs(result[key],False)
  self.assertEqual(len(result['scientific_source_checks']['same_AST_functions']),20);self.assertEqual(result['fresh_cache_control']['actual_control_files'],77)

if __name__=='__main__':unittest.main(verbosity=2)
