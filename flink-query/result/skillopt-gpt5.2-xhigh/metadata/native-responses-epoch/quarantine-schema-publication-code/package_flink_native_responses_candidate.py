"""Flink quarantine-schema compatibility over the fixed adopted NativeV2 publisher.

Default performs no file/env/key reads or writes. Explicit inspect is read-only;
stage requires the original full nine-run gates and separate root authorization.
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
OLD = HERE.parent/'native-responses-v2-scoped-maintenance-publication-candidate'
OLD_DISPATCHER_SHA = '6cc70a2f80bafff38677fd32019aad2d03af475d63ec3eebfce0a0e5b98b28e9'
COMPAT_SHA = '1b0772be9aad7af8522bc9da7702c19f5d78e1089e28b81c579c4e68d825bac7'
TASK = 'flink-query'


def module(path, pin, name):
    data = path.read_bytes()
    assert hashlib.sha256(data).hexdigest() == pin, 'Pinned publication source changed'
    value = types.ModuleType(name)
    value.__file__ = str(path)
    exec(compile(data, str(path), 'exec'), value.__dict__)
    return value


def adapt_preserved(node, stage=False):
    """Exactly one load changes; original put copies and all later gates stay."""
    count = 0
    class Edit(ast.NodeTransformer):
        def visit_Assign(self, item):
            nonlocal count
            if ast.unparse(item) == "preserved = load(controls / 'PRESERVED_FILES.json')":
                count += 1
                item.value = ast.parse('_quarantine_preserved(controls, '+('prior' if stage else 'record')+', failed)', mode='eval').body
            return self.generic_visit(item)
        def visit_Dict(self, item):
            item = self.generic_visit(item)
            # This is derived INDEX disclosure, never the copied PRESERVED file.
            if stage and any(isinstance(k,ast.Constant) and k.value == 'published_records_are_provenance_only_not_training_ready_rollouts' for k in item.keys):
                item.keys.append(ast.Constant('quarantine_schema_compatibility'))
                item.values.append(ast.parse("preserved['_schema_compatibility']",mode='eval').body)
            return item
    node = Edit().visit(node)
    assert count == 1, 'Pinned quarantine load seam changed'
    return node


def adapt_noadmin(node):
    count = 0
    class Edit(ast.NodeTransformer):
        def visit_Assert(self, item):
            nonlocal count
            if ast.unparse(item.test) == "stop.get('signal') == 'NONE'":
                item.test = ast.parse('_quarantine_noadmin_signal(stop, controls)', mode='eval').body
                count += 1
            return item
        def visit_Return(self, item):
            assert isinstance(item.value, ast.Dict)
            item.value.keys.append(ast.Constant('administrative_signal'))
            item.value.values.append(ast.parse("stop.get('signal')", mode='eval').body)
            return item
    node = Edit().visit(node)
    assert count == 1, 'Pinned no-admin assertion changed'
    return node


def load_adapter():
    old = module(OLD/'package_flink_native_responses_candidate.py', OLD_DISPATCHER_SHA, 'fixed_adopted_flink_dispatcher')
    compat = module(HERE/'quarantine_schema_compat.py', COMPAT_SHA, 'finite_flink_quarantine_compatibility')
    base, helper = old.load_adapter()
    tree = ast.parse((ROOT/old.BASE_REL).read_bytes())
    base.__dict__['_quarantine_preserved'] = compat.preserved_for_publication
    base.__dict__['_quarantine_noadmin_signal'] = compat.noadmin_signal
    old.changed_function(tree, 'quarantine_native_facts', base.__dict__, adapt_noadmin)
    old.changed_function(tree, 'quarantine_records', base.__dict__, adapt_preserved)
    old.changed_function(tree, 'stage', base.__dict__, lambda node:adapt_preserved(old.adapt_stage(node), stage=True))
    original_recovery = base.recovery_evidence_plan
    def recovery(task):
        value = original_recovery(task)
        # Prove all nine exclusions now, before the base stage's key/config read.
        records = base.quarantine_records(task, base.load(base.BATCH/'plan.json')['tasks'][task], base.load(base.BATCH/'status.json'))
        assert len(records) == 9
        sources = {x['source'] for x in value['files']}
        targets = {x['destination'] for x in value['files']}
        for name in ('quarantine_schema_compat.py', 'package_flink_native_responses_candidate.py',
                     'FINITE_FLINK_QUARANTINE_BINDINGS.json', 'REQUIREMENTS_AND_DESIGN.json'):
            path = HERE/name
            source = path.relative_to(ROOT).as_posix()
            destination = 'metadata/native-responses-epoch/quarantine-schema-publication-code/'+name
            assert source not in sources and destination not in targets, 'Duplicate schema provenance destination'
            value['files'].append({'source':source,'destination':destination,
                'source_sha256':hashlib.sha256(path.read_bytes()).hexdigest(),
                'role':'Finite nine-Flink quarantine provenance compatibility; unchanged original control copies'})
            sources.add(source); targets.add(destination)
        value['quarantine_schema_compatibility'] = {'verified_Flink_exclusions':9,
            'reserves_exclusions_not_selected':8,'original_control_bytes_supplied_unchanged_to_original_sanitizer':True,
            'published_copy_sanitized_per_original_policy':True,
            'failed_raw_selected':False}
        return value
    base.recovery_evidence_plan = recovery
    return base, helper


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    modes = parser.add_mutually_exclusive_group()
    modes.add_argument('--inspect', action='store_true')
    modes.add_argument('--stage', action='store_true')
    args = parser.parse_args(argv)
    if not args.inspect and not args.stage:
        print('{"candidate_only":true,"task":"flink-query","stage":false,"remote_write":false,"key_read":false}')
        return
    base, helper = load_adapter()
    if args.stage:
        assert helper.v7_ready(), 'Reviewed V7 runtime binding pending; no key read or stage'
        base.stage(TASK)
        return
    check = base.task_readiness(TASK)
    context = base.context_companion_plan(TASK, check['runs'])
    delivery = base.recovery_evidence_plan(TASK)
    import json
    print(json.dumps({'task':TASK,'ready':check['ready'] and context['ready'] and delivery['ready'],
        'formal_valid_trials':check['formal_valid_trials'],'required_trials':9,
        'contexts':len(context['companions']),'metadata_files':len(delivery['files']),
        'verified_Flink_exclusions':9,'reserves_exclusions_not_selected':8,
        'blocking_findings':check['blocking_findings']+context['blocking_findings']+delivery['missing_required_sources'],
        'stage_produced':False,'key_read':False,'remote_writes':False}, ensure_ascii=False))


if __name__ == '__main__':
    main()
