"""Rebuild two frozen Druid patches; never edit method source or old scores."""
import hashlib,io,json,shutil,subprocess,tarfile,time,sys
from pathlib import Path
from benchflow._utils.task_authoring import task_digest
from frozen_patch_bytes import recorded_patch_bytes

D=Path('/mnt/d/project/skillrevise-handoff-experiments')
E=D/'results/Intermediate-Evidence-Supplement'
O=D/'runs/remaining26-reexecution-20261216-r1'
CLONE=Path('/mnt/d/project/skill-repair-benchmark-results')
read=lambda p:json.loads(p.read_text())
sha=lambda b:hashlib.sha256(b).hexdigest()
rows=read(E/'remaining62_action_matrix_20261216.json')['records']

def docker(*args,input=None,timeout=120):
    p=subprocess.run(['docker',*args],input=input,capture_output=True,timeout=timeout)
    if p.returncode:raise RuntimeError(p.stderr.decode(errors='replace')[-1800:])
    return p.stdout

for plan in read(O/'private_plan.json'):
    if plan['task']!='fix-druid-loophole-cve':continue
    run=plan['run']
    suffix=next((a.split('=',1)[1] for a in sys.argv[1:] if a.startswith('--suffix=')),None)
    if suffix and not run.endswith(suffix):continue
    attempt=next((a.split('=',1)[1] for a in sys.argv[1:] if a.startswith('--attempt=')),'r4')
    assert attempt in ['r4','r5','r6']
    folder=O/('programs-druid-'+attempt)/run
    if (folder/'receipt.json').exists():continue
    folder.mkdir(parents=True,exist_ok=True)
    rec=dict(source_run=run,task=plan['task'],block=plan['block'],model_calls=0,
             original_outcome=plan['source_outcome'],old_score_not_replaced=True,
             kind='independent_frozen_patch_build',state='preflight',start=time.time())
    name='remaining4-druid-'+attempt+'-'+run[-12:] if attempt!='r4' else 'remaining4-druid-'+run[-12:];created=False
    def execute(args,label,budget=1800):
        with (folder/(label+'.stdout')).open('wb') as out,(folder/(label+'.stderr')).open('wb') as err:
            p=subprocess.Popen(['docker','exec','-w','/root/druid',name,*args],stdout=out,stderr=err)
            start=time.monotonic();reason=None
            while p.poll() is None:
                if shutil.disk_usage(D).free<10*1024**3:reason='D free below10GiB'
                if time.monotonic()-start>budget:reason='fixed phase timeout'
                if reason:
                    subprocess.run(['docker','stop','-t','2',name],capture_output=True,timeout=20)
                    p.wait(timeout=20);break
                time.sleep(2)
        result=dict(returncode=p.returncode,elapsed=time.monotonic()-start,argv=args)
        if reason:result['stopped']=reason
        return result
    try:
        assert shutil.disk_usage(D).free>=15*1024**3,'Heavy build start reserve15GiB'
        available=int(next(l.split()[1] for l in Path('/proc/meminfo').read_text().splitlines() if l.startswith('MemAvailable:')))*1024
        assert available>=5*1024**3,'Need5GiB available RAM'
        route=plan['route'];task=Path(route['tasks_root'])/plan['task']
        req=read(Path(plan['source'])/'executor_request.json')
        assert task_digest(task)==req['task_digest'],'Frozen task differs'
        image=route['image_id'];docker('image','inspect',image)
        row=next(r for r in rows if r['run']==run)
        refs=[f for f in row['original_scoring_and_patch_references'] if f['kind']=='patch' and f['path'].endswith('.patch')]
        assert len(refs)==(1 if run.endswith('808fe8194a52') else 7)
        patches=folder/'patches';patches.mkdir(exist_ok=True);provenance=[]
        for f in refs:
            checkout=(CLONE/f['repository']['git_path']).read_bytes()
            b,recovery=recorded_patch_bytes(checkout,f['sha256'])
            assert b'***REDACTED***' not in b
            p=patches/Path(f['path']).name;p.write_bytes(b)
            provenance.append(dict(file=p.name,sha256=sha(b),checkout_sha256=sha(checkout),byte_recovery=recovery,original_git_path=f['repository']['git_path']))
        rec.update(image_id=image,task_digest=req['task_digest'],patches=provenance,
                   resource_policy='Serial4GiB RAM/no swap,2CPU;15GiB D start/10GiB continuous stop. Docker VHD is on D.',
                   environment_adaptation='Build-time public Maven network allowed; no model, no hidden verifier before build. Saved patches unchanged.')
        (folder/'executed_queue_source.py').write_bytes(Path(__file__).read_bytes())
        docker('create','--pull=never','--name',name,'--memory','4g','--memory-swap','4g','--cpus','2',
               '--pids-limit','512','--network','bridge','-e','MAVEN_OPTS=-Xmx2560m',
               '-v',str(patches)+':/saved-patches:ro','--entrypoint','/bin/bash',image,'-lc','sleep 14400')
        created=True;docker('start',name)
        (folder/'base_git_identity.txt').write_bytes(docker('exec','-w','/root/druid',name,'git','rev-parse','HEAD'))
        for f in provenance:
            p=patches/f['file'];strip='1' if p.read_bytes().startswith(b'diff --git') else '0'
            rec.setdefault('patch_application',[]).append(execute(['patch','--batch','--forward','-p'+strip,'-i','/saved-patches/'+p.name],'patch-'+p.stem,60))
            assert rec['patch_application'][-1]['returncode']==0,'Saved patch failed; no guessed replacements'
        docker('exec',name,'mkdir','-p','/root/patches')
        for p in patches.iterdir():docker('cp',str(p),name+':/root/patches/'+p.name)
        (folder/'applied_source.diff').write_bytes(docker('exec','-w','/root/druid',name,'git','diff'))
        command=next(c for c in plan['commands'] if 'mvn clean package ' in c['command'])
        # Remove only the historical log-tail pipe, not any Maven flags.
        build=command['command'].split(' 2>&1 | tail',1)[0]
        rec['saved_build_command']=command
        rec['build']=execute(['/bin/bash','-o','pipefail','-lc',build],'build',3600)
        assert not rec['build'].get('stopped'),'Build resource/time guard fired'
        archive_script='''import pathlib,tarfile,sys
root=pathlib.Path('/root/druid')
paths=list(pathlib.Path('/root/patches').glob('*.patch'))
paths += [p for p in root.rglob('*') if p.is_file() and (p.suffix=='.java' or (p.suffix=='.jar' and 'target' in p.parts)) and '.git' not in p.parts]
with tarfile.open(fileobj=sys.stdout.buffer,mode='w|gz') as tar:
 for p in sorted(set(paths)):tar.add(str(p),arcname=str(p).lstrip('/'),recursive=False)
'''
        raw=docker('exec',name,'python3','-c',archive_script,timeout=240)
        assert len(raw)<128*1024**2,'Export exceeds128MiB; retain container'
        (folder/'before_verifier.tar.gz').write_bytes(raw)
        changed={}
        with tarfile.open(fileobj=io.BytesIO(raw)) as archive:
            for m in archive:
                b=archive.extractfile(m).read();changed['/'+m.name]=dict(bytes=len(b),sha256=sha(b))
        rec['changed_files']=changed
        (folder/'before_verifier.json').write_text(json.dumps(dict(changed=changed,phase='before_verifier'),indent=2)+'\n')
        jars=[p for p in changed if '/target/' in p and p.endswith('.jar')]
        rec['built_jars']=jars
        rec['state']='build_completed_with_captured_outputs' if rec['build']['returncode']==0 and jars else 'build_failed_with_full_logs'
        rec['verification_scope']='Build evidence only; no claim that source/JAR inspection substitutes for original running-service vulnerability checks.'
        # Retain the exact writable workspace for inspection and subsequent original verifier.
        rec['retained_container']=name
    except Exception as exc:
        rec.update(state='blocked_or_partial',error=type(exc).__name__+': '+str(exc))
        if created:rec['retained_container']=name
    finally:
        if created:subprocess.run(['docker','stop','-t','2',name],capture_output=True,timeout=20)
        rec['end']=time.time();(folder/'receipt.json').write_text(json.dumps(rec,indent=2)+'\n')
        print(run,rec['state'],rec.get('error'),flush=True)
