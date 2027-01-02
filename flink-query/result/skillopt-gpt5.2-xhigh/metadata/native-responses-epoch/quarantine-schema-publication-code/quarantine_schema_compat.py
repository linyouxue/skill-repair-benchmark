"""Finite, read-only compatibility for nine retained Flink quarantine controls.

No I/O occurs on import. Returned compatibility fields exist only in RAM; the
publisher still copies each original control file's unchanged bytes.
"""
from __future__ import annotations
import hashlib
import json
from pathlib import Path, PurePosixPath

HERE = Path(__file__).absolute().parent
ROOT = HERE.parents[5]
BATCH = ROOT/'experiments/gpt52-generalization-xhigh-20261219'
BINDINGS_SHA = 'db367212286d0d7e504655b13c4d13cacfb467b7181bed20c6c7112cd41b65c8'
CONTROLS = frozenset(('ADMINISTRATIVE_STOP_REQUEST.json', 'PRESERVED_FILES.json',
    'ORIGINAL_STATUS_ROW.json', 'ORIGINAL_PLAN_SLOT.json', 'INDEPENDENT_QUARANTINE_REVIEW.json'))


def encoded(value):
    return (json.dumps(value, ensure_ascii=False, sort_keys=True, indent=2)+'\n').encode()


def require(condition, code):
    if not condition:
        raise AssertionError('quarantine_schema:'+code)


def digest(data):
    return hashlib.sha256(data).hexdigest()


def safe(path, parent):
    path, parent = Path(path), Path(parent)
    require(path.is_absolute() and parent.is_absolute(), 'absolute_path')
    require(path == path.resolve() and parent == parent.resolve(), 'canonical_no_symlink_path')
    require(path.is_relative_to(parent), 'contained_path')
    return path


def normalize_preserved(value, binding, failed):
    """Only the three exact registered shapes are admitted; no score coercion."""
    require(type(value) is dict and set(value) == set(binding['preserved_keys']), 'preserved_exact_keys')
    require(type(binding['identity']) is list and binding['identity'][0] == 'flink-query', 'Flink_only')
    schema = binding['schema']
    path_key = 'original_run' if schema == 'original-run-one' else 'original_output'
    require(value.get(path_key) == str(failed) == binding['failed_directory'], 'original_path_binding')
    require(('original_run' in value) != ('original_output' in value), 'one_path_alias')
    files = value.get('files_sha256')
    require(type(files) is dict and type(binding['original_files']) is int and len(files) == binding['original_files'] > 0, 'original_file_count')
    for rel, pin in files.items():
        require(type(rel) is str and bool(rel) and not PurePosixPath(rel).is_absolute()
            and '..' not in PurePosixPath(rel).parts and PurePosixPath(rel).as_posix() == rel, 'ledger_relative_path')
        require(type(pin) is str and len(pin) == 64 and all(x in '0123456789abcdef' for x in pin), 'ledger_sha256')
    if schema == 'legacy-original-output-four':
        require(all(value.get(k) is True for k in ('original_directory_not_moved', 'raw_model_evidence_unchanged', 'excluded_from_valid_trials')), 'legacy_literal_flags')
        require(value.get('native_score_produced') is False and value.get('native_reward', 'missing') is None, 'legacy_null_score')
    elif schema == 'modern-original-output-four':
        require(value.get('originals_remain_in_place') is True, 'modern_literal_flag')
        require(type(value.get('files_count')) is int and value['files_count'] == len(files), 'modern_files_count')
        require(value.get('scientific_score', 'missing') is None, 'modern_null_score')
        if 'failed_raw_local_only' in value:
            require(value['failed_raw_local_only'] is True, 'failed_raw_local_only')
    elif schema == 'original-run-one':
        require(value.get('private_raw_remains_in_place') is True, 'original_run_literal_flag')
        require(value.get('native_score', 'missing') is None, 'original_run_null_score')
    else:
        raise AssertionError('quarantine_schema:unknown_schema')
    result = dict(value)
    result.update(original_output=str(failed), excluded_from_valid_trials=True, original_directory_not_moved=True)
    result['_schema_compatibility'] = {
        'schema':schema, 'source_preserved_sha256':binding['controls_sha256']['PRESERVED_FILES.json'],
        'original_control_bytes_supplied_unchanged_to_original_sanitizer':True,
        'published_copy_sanitized_per_original_policy':True,
        'common_validation_fields_derived_from_registered_exclusion_and_verified_originals':True,
        'source_score_was_null':True}
    return result


def bindings():
    path = HERE/'FINITE_FLINK_QUARANTINE_BINDINGS.json'
    data = path.read_bytes()
    require(digest(data) == BINDINGS_SHA, 'bindings_pin')
    document = json.loads(data)
    require(document['schema'] == 'finite-nine-flink-quarantine-bindings-v1'
        and document['reserves_raw_or_controls_selected'] is False, 'bindings_schema')
    rows = document['bindings']
    require(type(rows) is list and len(rows) == 9 and len({x['controls'] for x in rows}) == 9
        and len({tuple(x['identity']) for x in rows}) == 9, 'finite_nine_unique')
    return rows


def preserved_for_publication(controls, record, failed):
    controls = safe(controls, BATCH/'quarantines')
    failed = safe(failed, BATCH/'runs/flink-query')
    rows = [x for x in bindings() if ROOT/x['controls'] == controls]
    require(len(rows) == 1, 'unregistered_control_directory')
    binding = rows[0]
    identity = [record.get(k) for k in ('task', 'split', 'trial', 'attempt')]
    require(identity == binding['identity'] and type(identity[2]) is type(identity[3]) is int, 'registered_identity')
    require(digest(encoded(record)) == binding['registered_record_sha256'], 'registered_record_changed')
    require(record.get('output') == str(failed) and record.get('quarantine_record') == str(controls), 'registered_paths')
    children = list(controls.iterdir())
    require({p.name for p in children} == CONTROLS and all(p.is_file() and not p.is_symlink() for p in children), 'safe_five_controls')
    documents = {}
    for path in children:
        data = path.read_bytes()
        require(digest(data) == binding['controls_sha256'][path.name], 'control_hash:'+path.name)
        documents[path.name] = json.loads(data)
    row, slot, review = (documents[x] for x in ('ORIGINAL_STATUS_ROW.json', 'ORIGINAL_PLAN_SLOT.json', 'INDEPENDENT_QUARANTINE_REVIEW.json'))
    require([row.get('task'), row.get('split'), row.get('trial'), row.get('attempt', 1)] == identity
        and row.get('output') == str(failed), 'original_status_identity')
    require(slot.get('split') == identity[1] and slot.get('trial') == identity[2]
        and slot.get('attempt', 1) == identity[3], 'original_slot_identity')
    require(review.get('review_complete') is True and review.get('healthy') is False, 'independent_unhealthy_review')
    value = normalize_preserved(documents['PRESERVED_FILES.json'], binding, failed)
    actual = {}
    for path in failed.rglob('*'):
        require(not path.is_symlink(), 'original_symlink')
        if path.is_file():
            actual[path.relative_to(failed).as_posix()] = digest(safe(path, failed).read_bytes())
    require(actual == value['files_sha256'], 'complete_original_files_and_hashes')
    return value


def noadmin_signal(stop, controls):
    """Two pinned natural-exit records use JSON null rather than string NONE."""
    require(stop.get('NO_ADMINISTRATIVE_SIGNAL') is True
        and stop.get('administrative_stop_requested') is False
        and stop.get('native_natural_exit') is True
        and type(stop.get('signal_count')) is int and stop['signal_count'] == 0, 'noadmin_truthful_flags')
    if stop.get('signal') == 'NONE':
        return True
    require('signal' in stop and stop['signal'] is None, 'noadmin_signal_value')
    controls = safe(controls, BATCH/'quarantines')
    allowed = ('incomplete-sse-flink-scale-r01-attempt02', 'local-finite-domain-flink-scale-r03-attempt08')
    require(controls.name in allowed, 'noadmin_null_finite_controls')
    row = next((x for x in bindings() if ROOT/x['controls'] == controls), None)
    require(row is not None, 'noadmin_registered_control')
    raw = (controls/'ADMINISTRATIVE_STOP_REQUEST.json').read_bytes()
    require(digest(raw) == row['controls_sha256']['ADMINISTRATIVE_STOP_REQUEST.json']
        and json.loads(raw) == stop, 'noadmin_original_control_hash')
    return True
