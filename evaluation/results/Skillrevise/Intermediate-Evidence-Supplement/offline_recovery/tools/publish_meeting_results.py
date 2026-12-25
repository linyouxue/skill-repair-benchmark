"""Export already completed meeting experiments; never execute models or graders.

Creates a new, credential-sanitized publication tree. Source results are immutable.
Large evidence archives are split into <=40 MiB parts for ordinary Git hosting.
"""
import csv
import gzip
import hashlib
import io
import json
from pathlib import Path
import re
import tarfile

ROOT = Path('/mnt/d/project/skillrevise-handoff-experiments')
WSL = Path('/home/eraser/skillrevise-handoff-experiments')
OUT = ROOT / 'results/Meeting-GitHub-20261130-r2'
CONTROL = OUT / 'controlled-skill-repair-experiments/result/skillrevise-gpt52-20261130'
MEETING = OUT / 'evaluation/results/Skillrevise/Meeting-Supplement-20261130'
PART = 40 * 1024**2
secrets = set()
redactions = 0
index = []


def read(p):
    return json.loads(p.read_text())


def clean(raw):
    global redactions
    try:
        text = raw.decode('utf-8')
    except UnicodeDecodeError:
        if any(s.encode() in raw for s in secrets):
            raise RuntimeError('Credential in binary; refuse publication')
        return raw
    for s in secrets:
        redactions += text.count(s)
        text = text.replace(s, '[REDACTED_SECRET]')
    text, n = re.subn(r'(?<![A-Za-z0-9])(?:sk-[A-Za-z0-9_-]{24,}|AKIA[A-Z0-9]{16})', '[REDACTED_SECRET]', text)
    redactions += n
    # Preserve non-secret config placeholders; redact credential-bearing fields.
    text, n = re.subn(r'(?i)("(?:authorization|api_key|apikey|access_token|password)"\s*:\s*)"(?:\\.|[^"\\])*"',
                      r'\1"[REDACTED_SECRET]"', text)
    redactions += n
    return text.encode()


def data(p):
    raw = p.read_bytes()
    return gzip.compress(clean(gzip.decompress(raw)), mtime=0) if p.suffix == '.gz' else clean(raw)


def put(p, target):
    if p.is_symlink():
        raise RuntimeError('Symlink requires explicit review: ' + str(p))
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_bytes(data(p))


def write(p, obj):
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_bytes(clean(json.dumps(obj, ensure_ascii=False, indent=2).encode()))


def text(p, value):
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(value, encoding='utf-8')


def copytree(src, dest):
    for p in sorted(src.rglob('*')):
        if p.is_file() and '__pycache__' not in p.parts and p.suffix != '.pyc':
            put(p, dest / p.relative_to(src))


def pack(files, dest, label):
    """An explicit allowlist only; never recursively include workspaces/forensics."""
    members = sorted({str(p): (p, name) for p, name in files}.values(), key=lambda x: x[1])
    if not members:
        return
    dest.parent.mkdir(parents=True, exist_ok=True)
    with tarfile.open(dest, 'w:gz', compresslevel=6) as tar:
        for p, name in members:
            if p.is_symlink() or name.startswith('/') or '..' in Path(name).parts:
                raise RuntimeError('Unsafe archive member')
            raw = data(p)
            entry = tarfile.TarInfo(name)
            entry.size = len(raw)
            tar.addfile(entry, io.BytesIO(raw))
    digest = hashlib.sha256(dest.read_bytes()).hexdigest()
    if dest.stat().st_size > PART:
        parts = []
        with dest.open('rb') as f:
            for number in range(1, 10000):
                chunk = f.read(PART)
                if not chunk:
                    break
                part = dest.with_name(dest.name + f'.part{number:03d}')
                part.write_bytes(chunk)
                parts.append(part.relative_to(OUT).as_posix())
        dest.unlink()  # Only this newly generated, validated archive, after splitting.
    else:
        parts = [dest.relative_to(OUT).as_posix()]
    index.append(dict(label=label, files=len(members), archive_sha256=digest, parts=parts))


def runfiles(root):
    names = {'benchmark_result.json', 'result.json', 'results.jsonl', 'rewards.jsonl',
             'config.json', 'prompts.json', 'timing.json', 'executor_request.json'}
    for p in root.rglob('*'):
        if not p.is_file():
            continue
        rel = p.relative_to(root)
        if rel.parts[0] in {'trajectory', 'verifier', 'trainer'} or rel.parts[:2] == ('inputs', 'skills') or (len(rel.parts) == 1 and p.name in names):
            yield p, rel.as_posix()


def methodfiles(home):
    names = {'result.json', 'summary.json', 'state.json', 'command.json', 'manifest.json',
             'images.json', 'principles_after.json', 'code_sha256.json', 'checkpoint_recovery.json',
             'runtime_adaptation.json', 'scheduling_adaptation.json', 'wrong_image_abort.json'}
    for p in home.rglob('*'):
        if not p.is_file():
            continue
        rel = p.relative_to(home)
        if '__pycache__' in rel.parts or p.suffix == '.pyc':
            continue
        # Explicitly exclude job app workspaces, image data, credentials and the
        # aborted_app_workspace.tar.gz private forensics mentioned in the audit.
        if rel.parts[0] in {'requests', 'versions', 'code'} and not p.name.endswith(('.tar.gz', '.zip')):
            yield p, rel.as_posix()
        elif len(rel.parts) == 1 and (p.name in names or p.name.startswith('skillrevise_bundle')):
            yield p, rel.as_posix()


def main():
    if OUT.exists():
        raise RuntimeError('Publication output already exists; refuse overwrite')
    for env in [ROOT / '.env.unified.local', WSL / '.env.unified.local']:
        if env.is_file():
            for line in env.read_text().splitlines():
                if '=' not in line or line.lstrip().startswith('#'):
                    continue
                k, v = line.split('=', 1)
                v = v.strip().strip('\"\'')
                if re.search('KEY|TOKEN|PASSWORD|SECRET', k) and len(v) > 12 and not v.startswith(('$', '<')):
                    secrets.add(v)
    source = ROOT / 'results/SkillRevise-Meeting-20261123-20261128'
    progress = read(source / 'recovery_progress.json')
    matrix = read(source / 'final_artifact_matrix.json')
    assert progress['controlled']['execution_metadata_complete'] == 22
    assert progress['opus_extension']['execution_metadata_complete'] == 13
    assert matrix['artifact_gate_complete'] and not matrix['issues']
    copytree(source, MEETING / 'indexes')
    # These are already-completed operator reviews, not new human certifications.
    for p in (ROOT / 'docs/audits').glob('*.json'):
        if p.name.startswith(('meeting_', 'gpt52_', 'opus47_')):
            put(p, MEETING / 'audits' / p.name)
    for p in [ROOT/'实验情况_20261123.md', ROOT/'docs/SkillRevise_异常修复补跑_20261130.md',
              ROOT/'docs/SkillRevise_20261123清单核对与补跑_20261128.md']:
        put(p, MEETING / 'documentation' / p.name)
    pack([(p, p.name) for p in (ROOT/'scripts').glob('*') if p.suffix in {'.py','.sh'}],
         MEETING/'source/current_operator_scripts_not_historical_code.tar.gz', 'current_operator_scripts')
    run_roots = {}
    for slot in matrix['slots']:
        for run in slot['runs']:
            run_roots[run['root']] = run['run_id']
    summaries = []
    sources = {}
    for kind, dest in [('controlled', CONTROL/'trials'), ('opus_extension', MEETING/'opus_extension/tasks')]:
        for name, entry in sorted(progress[kind]['completed'].items()):
            p = Path(entry['source'])
            p = p/'result.json' if p.is_dir() else p
            obj = read(p)
            rows = obj['bundle_results']
            row = rows[0] if kind == 'controlled' else next(x for x in rows if x['task']['task_id'] == name)
            home = p.parent
            sources[str(home)] = home
            selected = row.get('selected_trace') or row['initial_trace']
            target = dest/name
            write(target/'result.json', dict(experiment_config=obj.get('experiment_config'), bundle_results=[row]))
            for fn in ['state.json','command.json','manifest.json','images.json','checkpoint_recovery.json']:
                if (home/fn).is_file(): put(home/fn,target/fn)
            if kind == 'controlled':
                copytree(home/'input', target/'input')
                copytree(home/'candidate', target/'candidate')
                bundle = home/'candidate/skills'
            else:
                bundle = Path((selected['metadata'].get('candidate_bundle') or {}).get('root',
                    str(WSL/'runs/opus47-extension13-20261128/tasks'/name/'environment/skills')))
                if not bundle.is_dir(): raise RuntimeError('Missing selected bundle: '+str(bundle))
                copytree(bundle, target/'selected_skill')
            if not bundle.is_dir(): raise RuntimeError('Missing selected bundle: '+str(bundle))
            hashes={f.relative_to(bundle).as_posix():hashlib.sha256(f.read_bytes()).hexdigest() for f in bundle.rglob('*') if f.is_file()}
            write(target/'selected_skill_source_sha256.json',hashes)
            category=('initial_pass_no_revision' if row['initial_trace']['success'] and not row['episodes'] else
                      'revised_pass' if selected['success'] else 'valid_failure')
            summaries.append(dict(kind=kind,id=name,task_id=row['task']['task_id'],category=category,
                reward=selected['metadata'].get('reward'),success=selected['success'],
                initial_run_id=row['initial_trace']['run_id'],selected_run_id=selected['run_id'],
                source=str(p),record=(target/'result.json').relative_to(OUT).as_posix()))
    # Preserve invalid attempts separately; they are not authoritative outcomes.
    for batch in ['controlled-gpt52-20261128','controlled-gpt52-setup-retry1-20261128','controlled-gpt52-disk-recovery1-20261128',
                  'controlled-gpt52-infra-recovery2-20261130','controlled-gpt52-infra-checkpoint-run1-20261130']:
        for home in (WSL/'runs'/batch).glob('*'):
            if home.is_dir() and (home/'state.json').exists(): sources[str(home)] = home
    ext=WSL/'runs/opus47-extension13-20261128'
    for home in list((ext/'batches').glob('*'))+list(ext.glob('infra-recovery-*/*/batches/*')):
        if home.is_dir(): sources[str(home)] = home
    for number,home in enumerate(sorted(sources.values()),1):
        files=list(methodfiles(home))
        if files: pack(files,MEETING/f'evidence/methods/{number:03d}-{home.name}.tar.gz',str(home))
        # Include ended bad rollouts with text-only runtime evidence; no app archive.
        for result in (home/'jobs').glob('*/*/benchmark_result.json'):
            run_roots[str(result.parent)] = result.parent.name
    audit=read(ROOT/'docs/audits/meeting_20261128_initial_audit.json')
    for group in ['historical_gpt52','opus47_final5']:
        a=audit[group]
        for item in a['results']:
            path=Path(a['jobs_parent'])/item['run_id']
            if not path.is_dir(): raise RuntimeError('Missing historical final run: '+str(path))
            run_roots[str(path)] = item['run_id']
    agent=WSL/'runs/unified/opus47-missing-final5-20261128/agentops-supported-python-v1-r2'
    if agent.is_dir():
        pack([(p,p.relative_to(agent).as_posix()) for p in agent.rglob('*') if p.is_file() and p.suffix in {'.json','.txt','.log','.sh','.patch','.diff'}],
             MEETING/'evidence/agentops-supported-python-v1-r2.tar.gz','verifier-only: official supported matrix; original six-version record retained')
    for number,(path,run_id) in enumerate(sorted(run_roots.items()),1):
        pack(list(runfiles(Path(path))), MEETING/f'evidence/runs/{number:03d}-{run_id}.tar.gz',path)
        if number%10==0: print('Packed rollouts',number,'/',len(run_roots),flush=True)
    write(MEETING/'results_summary.json',summaries)
    write(CONTROL/'summary.json',dict(conditions=22,trials=[x for x in summaries if x['kind']=='controlled'],
        semantic_review='AI-assisted operator reviews; no human Gold signoff',evidence='../see evaluation/results/Skillrevise/Meeting-Supplement-20261130'))
    write(MEETING/'evidence/archive_index.json',index)
    write(MEETING/'publication_validation.json',dict(controlled=22,opus_extension=13,artifact_gate_unique_rollouts=80,
        artifact_gate_healthy=True,source_directories=len(sources),archived_run_directories=len(run_roots),
        credential_redactions=redactions,excluded_private_forensics=True,model_calls=0,scoring_calls=0))
    text(MEETING/'README.md', '''# SkillRevise：2026-11-23 分工补交（2026-11-30）

本目录仅整理已有实验，没有新增模型、优化或评分调用。22条GPT-5.2控制条件和13道Opus新增题均有完整权威结果；80份去重执行证据通过结构门控（67份本地执行、13份发布的Opus起始失败证据）。不是所有题通过，也不是人工Gold签字认证。

## 对应文档要求

- GPT-5.2控制22条：见仓库 `controlled-skill-repair-experiments/result/skillrevise-gpt52-20261130`。保留5位置提示、12留一、5多点条件，不按task_id合并。起始条件包直接通过不算优化器修复成功。
- 无提示5题：`indexes/unhinted_controls.json` 复用已有SkillRevise结果，不是no-skill；对应7份去重历史执行均在证据中。
- GPT点名3题：实验已存在、经核对复用，lab-unit-harmonization和设备维护1.0，SimPO有效失败0.0；来源与运行ID见初始审计。
- Opus点名5题：独立最终冻结包执行已补齐。AgentOps原六Python版本评分受环境污染；官方supported-python-v1的五环境补验单独保留，不覆盖原评分，不称为原六版本通过。
- Opus扩展13题：`opus_extension/tasks` 含完整选定Skill和逐轮诊断/选择记录。`results_summary.json` 列全部权威来源，原坏尝试保留但不参与有效选择。
- 旧Opus15题：已公开在 `evaluation/results/Skillrevise/ClaudeOpus47-Fail39-R4`，本次补充5题执行及旧10题审核。审核隔离D3端口冲突、reserves及shock-supply外部数据访问限制，不能将结构健康等同公平能力失败，不能宣称旧15题均已无保留验收。
- 官方固定清单是28题、29组缺陷；制造排程因任务/verifier契约冲突被排除，未伪造第29题结果。

## 机制、证据及限制

保留SkillRevise原bundle选择、诊断、种子原则BM25检索、迭代修订和非退化接受机制；最多3个目标文件、每目标3轮。实际设置以启动时冻结代码、command及原始请求为准，不以当前源码冒充历史源码。没有跨条件原则学习。GPT执行请求中未显式设置的参数不能仅凭环境变量声称生效。

旧Opus39题诊断复用GPT选出的失败材料；新增13题来自公开Opus自身失败记录。这是不同诊断证据来源，不能静默称为统一同源Opus28题实验。原始发布证据走openrouter，不伪称本轮塔图云新基线。

视觉稳定性恢复评分1.0，但模型移除了任务要求保留的h-48类；官方verifier未覆盖这一约束。保留评分并披露规则偏离，不为提高分数重采样。其他限制见audits及documentation。任务0分是有效研究结果，不等同基础设施错误。

`evidence/archive_index.json` 映射源目录、候选/执行与档案；`indexes/final_artifact_matrix.json` 映射权威35条件与80份证据。档案保存请求/回复、完整文本轨迹、usage、verifier分项及训练行；主机绝对路径为历史溯源字段。公开前清除实际密钥及凭据字段；未公开aborted_app_workspace私密取证包、环境密钥文件、镜像、VHD、可重获任务数据和应用工作区二进制。故这不是全部主机目录的原样副本。

若档案有.part001等分片，按编号二进制拼接后按archive_index中的整体SHA256验证，再解压tar.gz。每个发布文件有SHA256SUMS.json校验；校验针对脱敏公开副本，不替代原始证据哈希。当前operator脚本明确标为非历史源码，真实历史快照在方法档案中。

本次没有追加同模型8题完整Gold资格对照；也没有重新运行人工标注Judge。已发表的Gold31、专项和泛化实验不在本轮新增调用范围内。人工语义签字仍未完成。
''')
    text(CONTROL/'README.md', '''# SkillRevise — GPT-5.2 控制实验22条

2026-11-23分工补交；22/22权威条件均已完成，包含通过与有效失败。逐条件完整输入、候选Skill、result.json、实际来源批次、运行ID和原始Skill哈希见trials/与summary.json。

完整逐轮请求/回复、全部候选执行轨迹、verifier分项、原坏尝试与精确检查点恢复记录集中于仓库 `evaluation/results/Skillrevise/Meeting-Supplement-20261130/evidence`，由archive_index索引。没有将旧Opus资格对照冒充本轮GPT资格对照，也没有追加8题资格执行。

原SkillRevise机制：最多3个目标、每目标3轮修订，通用种子原则BM25，非退化接受，起始包通过即跳过修订；每条件独立，不跨条件学习。只改SKILL.md，原支持脚本保留。位置提示仅提供给修复器，Gold保留改动仅限发布条件允许的非目标背景。

起始通过不是修复成功，等分接受不代表目标缺陷修好；summary是实际任务执行得分，不是人工Gold语义修复率。参数以保存的实际请求和启动代码为准。全部人工/AI审核边界及口径限制见配套Meeting-Supplement README。
''')
    for dest in [CONTROL,MEETING]:
        write(dest/'SHA256SUMS.json',{p.relative_to(dest).as_posix():hashlib.sha256(p.read_bytes()).hexdigest() for p in dest.rglob('*') if p.is_file()})
    print('EXPORT COMPLETE',len(list(OUT.rglob('*'))),'entries',flush=True)


if __name__ == '__main__':
    main()
