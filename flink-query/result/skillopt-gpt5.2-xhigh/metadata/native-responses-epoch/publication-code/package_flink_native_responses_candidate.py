"""NEW Flink-only adapter for the exact reviewed packager, no remote operations.

Default is a literal dry reply: no file/env/key/native imports or writes. Explicit
--inspect reads only public evidence and never reads a key or writes a report.
--stage retains the original nine-run/context/provenance-before-key ordering,
recursive exact-key/privacy scan, immutable copies, scores and <95MB Git blobs.
Actual nine-run, context, task and matrix evidence must all pass before stage.
"""
from __future__ import annotations
import sys
sys.dont_write_bytecode = True
import argparse
import ast
import hashlib
from pathlib import Path
import types

HERE = Path(__file__).absolute().parent
ROOT = HERE.parents[5]
BASE_REL = 'scripts/package_generalization_xhigh.py'
BASE_SHA = 'a05a9ea3bf920b655fb045c9b34275c644f4dd77e6e577f79149b94f14885eec'
TASK = 'flink-query'
HELPER_SHA = 'e2ee1aa3b576f520ed396697c35f22934b9b3e6ecd738a5ec94e0a6cade2daaf'


def load_helper():
    path = HERE/'flink_native_responses_publication.py'
    data = path.read_bytes()
    assert hashlib.sha256(data).hexdigest() == HELPER_SHA, 'Candidate helper source changed'
    module = types.ModuleType('native_responses_publication_candidate_helper')
    module.__file__ = str(path)
    exec(compile(data, str(path), 'exec'), module.__dict__)
    return module


def changed_function(tree, name, namespace, mutate):
    node = next(x for x in tree.body if isinstance(x, ast.FunctionDef) and x.name == name)
    node = mutate(node)
    output = ast.fix_missing_locations(ast.Module(body=[node], type_ignores=[]))
    exec(compile(output, str(HERE/'package_flink_native_responses_candidate.py'), 'exec'), namespace)
    return namespace[name]


def adapt_profile(node):
    wanted=ast.dump(ast.parse("event['request']['body']['reasoning_effort'] == 'xhigh'",mode='eval').body,include_attributes=False)
    matches=[x for x in ast.walk(node) if isinstance(x,ast.Assert) and ast.dump(x.test,include_attributes=False)==wanted]
    assert len(matches)==1,'Pinned legacy profile assertion changed'
    matches[0].test=ast.parse('_native_profile(event,audit)',mode='eval').body
    loop=next(x for x in ast.walk(node) if isinstance(x,ast.For) and ast.unparse(x.iter)=="('INPUT_GATE.json', 'ENVIRONMENT_ACCEPTANCE.json', 'OUTPUT_EXPORT.json')")
    assert len(loop.body)==1 and isinstance(loop.body[0],ast.Assert)
    loop.body[0].test=ast.parse("_native_local_gate(out,audit,name,load(out/name)['passed'])",mode='eval').body
    # Replace only the five legacy aggregate-entry assertions with one explicit
    # version-aware assertion. Full native source/score/artifact gates remain.
    main=next(x for x in node.body if isinstance(x,ast.For) and ast.unparse(x.iter)=="spec['slots']")
    i=next(i for i,x in enumerate(main.body) if isinstance(x,ast.Assign) and ast.unparse(x.targets[0])=='ar')
    assert len(main.body[i:i+5])==5 and isinstance(main.body[i],ast.Assign) and all(isinstance(x,ast.Assert)for x in main.body[i+1:i+5])
    main.body[i:i+5]=ast.parse('assert _native_aggregate_entry(aggregate,indexed,split,trial,auditfile,audit,out)').body
    return node


def adapt_converter(node):
    loop=next(x for x in ast.walk(node) if isinstance(x,ast.For) and isinstance(x.target,ast.Tuple) and ast.unparse(x.target)=='(key, row)')
    start=next(i for i,x in enumerate(loop.body) if isinstance(x,ast.Assign) and any(isinstance(y,ast.Name) and y.id=='converter' for y in x.targets))
    assert isinstance(loop.body[start+1],ast.If)
    loop.body[start:start+2]=ast.parse('converter = _native_converter(record,manifest,adoption,audit)').body
    # C3 root-adoption schema is fixed by exact hashes, not fabricated fields.
    targets={"safe_local(Path(adoption['candidate_directory'])) == candidate", "adoption['manifest_sha256'] == record['manifest_sha256'] and adoption['context_views_sha256'] == record['context_views_sha256']"}
    found=set();out=[]
    for item in loop.body:
        if isinstance(item,ast.Assert) and ast.unparse(item.test) in targets:
            found.add(ast.unparse(item.test));continue
        if isinstance(item,ast.Assert) and ast.unparse(item.test)=="sha(converter.read_bytes()) == record['converter_sha256'] == manifest['converter_sha256'] == adoption['converter_sha256']":
            item.test=ast.parse("sha(converter.read_bytes()) == record['converter_sha256'] == manifest['converter_sha256']",mode='eval').body
        if isinstance(item,ast.Assert) and ast.unparse(item.test)=="adoption['direct_training_authorized_or_validated'] is False":
            item.test=ast.parse('_native_context_adoption(record,manifest,review,adoption,audit,candidate,views)',mode='eval').body
        out.append(item)
    assert found==targets,'Pinned context adoption seam changed'
    loop.body=out
    return node


def adapt_stage(node):
    """Exact finite integration edits; original copy/scoring/scan blocks stay unchanged."""
    seen = {'row_import':0, 'runtime_readme':0, 'epoch_note':0, 'epoch_counts':0, 'csv':0, 'context_original':0, 'links':0, 'legacy_metadata_skip':0, 'matrix':0, 'Flink_text':0, 'count_text':0, 'matrix_text':0, 'context_metadata_prefix':0}
    class Edit(ast.NodeTransformer):
        def visit_Constant(self, item):
            if type(item.value) is str:
                replacements = (
                    ('原 Responses 通道另有600秒透传默认值，现恢复为原计划的显式3600秒。',
                     '本轮 NativeV2 使用3600秒请求与collection预算；历史Chat通道配置不代表本轮协议。', 'Flink_text'),
                    ('协议题量为黄金储备每次43项，Flink scale/combined基础2648项、stages基础1324项。',
                     '协议基础题量为Flink scale/combined每次2648项、stages每次1324项。', 'count_text'),
                    ('：按已独立终审的运行更新；未满9条时仍为 partial，以表内完整性与已审数量标记为准。',
                     '：仅完整九条NativeV2独立终审与专名矩阵通过后发布，旧两条Chat只作历史参考。', 'matrix_text'))
                for before, after, name in replacements:
                    if before in item.value:
                        assert item.value.count(before) == 1
                        item.value = item.value.replace(before, after); seen[name] += 1
            return item
        def visit_BinOp(self,item):
            if ast.unparse(item)=="result_rel + '/metadata/context-companions/'":
                seen['context_metadata_prefix']+=1
                return ast.copy_location(ast.parse('_native_context_prefix(result_rel,row)',mode='eval').body,item)
            return self.generic_visit(item)
        def visit_ImportFrom(self, item):
            if item.module == 'flink_sse_publication_evidence' and [x.name for x in item.names] == ['flink_run_epoch_fields']:
                seen['row_import'] += 1
                return ast.copy_location(ast.Pass(), item)
            return item
        def visit_Assign(self, item):
            item = self.generic_visit(item)
            if len(item.targets)==1 and isinstance(item.targets[0],ast.Name):
                name=item.targets[0].id
                if name=='flink_runtime_readme':
                    item.value=ast.parse('_native_runtime_readme(delivery, links)',mode='eval').body;seen['runtime_readme']+=1
                elif name=='flink_epoch_note':
                    item.value=ast.parse('_native_disclosure',mode='eval').body;seen['epoch_note']+=1
            if any(isinstance(x,ast.Subscript) and isinstance(x.slice,ast.Constant) and x.slice.value=='transport_epoch_counts' for x in item.targets):
                for x in ast.walk(item.value):
                    if isinstance(x,ast.Tuple) and [y.value for y in x.elts if isinstance(y,ast.Constant)]==['retained-nonstream','fixed-Azure-SSE','fixed-AIHUBMIX-SSE']:
                        x.elts=[ast.Constant('flink-native-Responses-actual171-v2')];seen['epoch_counts']+=1
                return [item, *ast.parse("summary['API_protocol_counts'] = {'native-Responses': len(rows)}\nsummary['primary_protocol'] = 'NativeV2'\nsummary['primary_cohort_size'] = 9\nsummary['historical_Chat_reference_count_not_in_primary'] = 2\nsummary['homogeneous_transport_only_or_effort_effect_claim'] = False").body]
            return item
        def visit_For(self, item):
            item=self.generic_visit(item)
            if isinstance(item.target,ast.Name) and item.target.id=='p' and ast.unparse(item.iter)=="sorted(BATCH.glob('*.json'))":
                item.body[0:0]=ast.parse('if _native_skip_metadata(p.name):\n    continue').body
                seen['legacy_metadata_skip']+=1
            return item
        def visit_JoinedStr(self, item):
            item=self.generic_visit(item)
            for i,value in enumerate(item.values[:-2]):
                if isinstance(value,ast.Constant) and type(value.value)is str and value.value.endswith('metadata/RUNTIME_VERSION_MATRIX_'):
                    end=item.values[i+2]
                    assert isinstance(end,ast.Constant) and end.value.startswith('.json')
                    end.value='_native_v2'+end.value
            return item
        def visit_Expr(self, item):
            item=self.generic_visit(item)
            if isinstance(item.value,ast.Call):
                call=item.value
                if isinstance(call.func,ast.Attribute) and isinstance(call.func.value,ast.Name) and call.func.value.id=='context_index' and call.func.attr=='append':
                    seen['context_original']+=1
                    return [item,*ast.parse('_native_context_original(put, destination, companion)').body]
                if isinstance(call.func,ast.Name) and call.func.id=='put' and call.args and ast.unparse(call.args[0])=="result_rel + '/metadata/FILES.json'":
                    seen['csv']+=1;seen['matrix']+=1
                    return [*ast.parse('_native_runs_csv(put, eval_rel, rows)\n_native_put_matrix(put, eval_rel)').body,item]
                if isinstance(call.func,ast.Attribute) and isinstance(call.func.value,ast.Name) and call.func.value.id=='temp' and call.func.attr=='rename':
                    seen['links']+=1
                    return [*ast.parse('_native_validate_links(temp, task)').body,item]
            return item
    node=Edit().visit(node)
    assert all(n==(3 if key=='context_metadata_prefix' else 1) for key,n in seen.items()), ('Pinned stage seam changed',seen)
    return node


def load_adapter():
    helper=load_helper()
    path=ROOT/BASE_REL;data=path.read_bytes()
    assert hashlib.sha256(data).hexdigest()==BASE_SHA, 'Reviewed base packager source changed'
    module=types.ModuleType('reviewed_flink_native_packager')
    module.__file__=str(path)
    exec(compile(data,str(path),'exec'),module.__dict__)
    ns=module.__dict__; tree=ast.parse(data)
    ns.update(_native_context_prefix=helper.context_metadata_prefix, _native_profile=helper.profile_gate, _native_local_gate=helper.local_gate, _native_aggregate_entry=helper.aggregate_entry, _native_context_adoption=helper.context_adoption, _native_converter=helper.verify_context_converter,
        _native_runtime_readme=helper.runtime_readme, _native_disclosure=helper.DISCLOSURE,
        _native_runs_csv=helper.put_runs_csv, _native_context_original=helper.put_context_original,
        _native_validate_links=helper.validate_staged_links, _native_skip_metadata=lambda name:name in ('CONTEXT_COMPANIONS_flink-query.json','RUNTIME_VERSION_MATRIX_flink-query.json'),
        _native_put_matrix=helper.put_primary_matrix, flink_run_epoch_fields=helper.native_epoch_fields)
    read=changed_function(tree,'task_readiness',ns,adapt_profile)
    contexts=changed_function(tree,'context_companion_plan',ns,adapt_converter)
    changed_function(tree,'stage',ns,adapt_stage)
    def readiness(task):
        assert task==TASK, 'Flink only'
        result=read(task)
        audit_path=module.BATCH/'AUDIT_flink-query.json'
        aggregate=module.load(audit_path) if audit_path.is_file() else {}
        if aggregate.get('review_complete'):
            assert aggregate.get('primary_protocol')=='NativeV2' and aggregate.get('historical_Chat_reference_count')==2
        for row in result['runs']:
            if row['ready']:
                source=ROOT/row['output'];audit=module.load(source/'INDEPENDENT_AUDIT.json')
                row.update(helper.native_epoch_fields(source,audit))
        return result
    def context_plan(task,runs,*,registration_file=None):
        assert task==TASK, 'Flink only'
        value=contexts(task,runs,registration_file=registration_file or module.BATCH/helper.PRIMARY_REGISTRY)
        for item in value['companions']:
            row=next(r for r in runs if (r['split'],r['trial'])==(item['split'],item['trial']))
            item['API_protocol']=row['API_protocol']
            item['primary_protocol']='NativeV2'
            if row['API_protocol']=='native-Responses':
                directory=ROOT/item['candidate_directory'];original=directory/'native-results.original.jsonl'
                manifest=module.load(directory/'MANIFEST.json')
                original_sha=helper.sha(original)
                assert original_sha==manifest['native_original_results_sha256']==helper.sha(ROOT/row['rollout_dir']/'results.jsonl')
                item.update(native_results_original_source=original.relative_to(ROOT).as_posix(),native_results_original_sha256=original_sha)
                item['source_sha256'][original.relative_to(ROOT).as_posix()]=original_sha
        return value
    def recovery(task):
        assert task==TASK, 'Flink only'
        return helper.evidence_plan(ROOT,module.BATCH)
    ns.update(task_readiness=readiness,context_companion_plan=context_plan,recovery_evidence_plan=recovery,
        TASKS={TASK:('scale','stages','combined')},__file__=str(HERE/'package_flink_native_responses_candidate.py'))
    return module,helper


def main(argv=None):
    parser=argparse.ArgumentParser(description=__doc__)
    modes=parser.add_mutually_exclusive_group()
    modes.add_argument('--inspect',action='store_true');modes.add_argument('--stage',action='store_true')
    args=parser.parse_args(argv)
    if not args.inspect and not args.stage:
        print('{"candidate_only":true,"task":"flink-query","stage":false,"remote_write":false,"key_read":false}')
        return
    base,helper=load_adapter()
    if args.stage:
        # Same order as the pinned base: complete uniform9 native/context/provenance before .env.
        assert helper.v7_ready(), 'Reviewed V7 runtime binding pending; no key read or stage'
        base.stage(TASK)
        return
    check=base.task_readiness(TASK)
    context=base.context_companion_plan(TASK,check['runs'])
    delivery=base.recovery_evidence_plan(TASK)
    import json
    print(json.dumps({'task':TASK,'ready':check['ready'] and context['ready'] and delivery['ready'],
        'formal_valid_trials':check['formal_valid_trials'],'required_trials':9,
        'contexts':len(context['companions']),'metadata_files':len(delivery['files']),
        'blocking_findings':check['blocking_findings']+context['blocking_findings']+delivery['missing_required_sources'],
        'stage_produced':False,'key_read':False,'remote_writes':False},ensure_ascii=False))


if __name__=='__main__':
    main()
