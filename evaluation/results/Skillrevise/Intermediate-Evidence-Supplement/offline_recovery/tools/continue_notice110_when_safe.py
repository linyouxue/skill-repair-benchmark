"""Background continuation; never bypass disk/memory reserves or touch other jobs."""
import json,shutil,subprocess,sys,time
from pathlib import Path
D=Path('/mnt/d/project/skillrevise-handoff-experiments');ROOT=Path('/home/eraser/skillrevise-handoff-experiments')
attempt=sys.argv[1] if len(sys.argv)>1 else 'r2'
assert attempt in ['r2','r3']
OUT=D/('runs/notice110-continuation-20261215'+('' if attempt=='r2' else '-'+attempt));OUT.mkdir(exist_ok=True,parents=True)
def save(**kw):(OUT/'status.json').write_text(json.dumps(dict(time=time.time(),**kw),indent=2)+'\n')
start=time.monotonic()
while True:
 free=shutil.disk_usage(D).free
 mem=int(next(l.split()[1] for l in Path('/proc/meminfo').read_text().splitlines() if l.startswith('MemAvailable:')))*1024
 if free>=15*1024**3 and mem>=2*1024**3:break
 save(stage='waiting_for_safety_reserve',D_free_GiB=round(free/1024**3,2),memory_available_GiB=round(mem/1024**3,2),minimum_D_GiB=15,model_jobs_started=0)
 if time.monotonic()-start>12*3600:save(stage='paused_reserve_unavailable_after12h',model_jobs_started=0);sys.exit(2)
 time.sleep(30)
save(stage='starting_serial_google_queue')
with (OUT/'google_queue.log').open('ab',buffering=0) as log:
 p=subprocess.run([sys.executable,'-B',str(D/'scripts/replay_notice_google_four.py'),attempt],cwd=ROOT,stdout=log,stderr=subprocess.STDOUT)
if p.returncode:
 save(stage='google_queue_stopped_for_review',returncode=p.returncode,logs=str(OUT/'google_queue.log'));sys.exit(p.returncode)
save(stage='google_queue_completed_builds_may_resume_separately')
print('Serial four-Google queue finished; original scores unchanged',flush=True)
