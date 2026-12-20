"""Score one exported classroom video and its cut list. Requires NumPy, ffprobe, ffmpeg."""
from pathlib import Path
import json, argparse, math, subprocess
from decimal import Decimal
import numpy as np

TOL=Decimal("0.35")
PICTURE_FPS=5

def read(p):
    return json.loads(p.read_text(encoding="utf-8-sig"))

def require(valid,msg):
    if not valid:raise ValueError(msg)

def number(v):
    require(type(v) in [int,float] and math.isfinite(v),"invalid number")
    return float(v)

def parse(report,d):
    cuts=[]
    for item in report["segments_removed"]:
        a,b=number(item["start"]),number(item["end"])
        require(0<=a<b<=d and (not cuts or a>=cuts[-1][1]),"unordered, overlapping or out-of-bounds cut")
        require(abs(b-a-number(item["duration"]))<=.10,"wrong cut duration")
        cuts.append((a,b))
    removed=sum(b-a for a,b in cuts)
    require(removed<d,"empty result")
    for field,expected in [("original_duration_seconds",d),("compressed_duration_seconds",d-removed),
                           ("removed_duration_seconds",removed),("compression_percentage",100*removed/d)]:
        require(abs(number(report[field])-expected)<=.20,field+" inconsistent with cuts")
    return cuts

def match_indices(truth,cuts):
    # Both lists are time ordered and GT is nonoverlapping. Never credit a GT twice.
    paired=[]
    unused=set(range(len(truth)))
    for cut_index,(a,b) in enumerate(cuts):
        left,right=Decimal(str(a)),Decimal(str(b))
        matches=[i for i in unused if abs(left-Decimal(str(truth[i]["start"])))<=TOL
                 and abs(right-Decimal(str(truth[i]["end"])))<=TOL]
        if matches:
            chosen=min(matches)
            unused.remove(chosen)
            paired.append((cut_index,chosen))
    return paired,unused

def media(path):
    data=json.loads(subprocess.check_output(['ffprobe','-v','error','-show_entries','format=duration:stream=codec_type,duration','-of','json',str(path)],timeout=25))
    d=float(data['format']['duration'])
    require({'audio','video'}<={s["codec_type"] for s in data["streams"]},"missing track")
    require(all(abs(float(s.get('duration',d))-d)<.35 for s in data['streams'] if s['codec_type'] in ['audio','video']),"track durations disagree")
    return d

def decode(path,mode):
    args=(['-map','0:a:0','-ac','1','-ar','4000','-f','s16le'] if mode=='audio' else
          ['-map','0:v:0','-vf',f'fps={PICTURE_FPS},scale=40:24:flags=area,format=gray','-f','rawvideo'])
    raw=subprocess.check_output(['ffmpeg','-v','error','-threads','2','-filter_threads','1','-i',str(path),*args,'pipe:1'],timeout=150)
    if mode=='audio':
        x=np.frombuffer(raw,dtype='<i2').astype(np.float32)
        return x
    return np.frombuffer(raw,np.uint8).reshape(-1,960).astype(np.float32)

def sound_match(src,dst,cuts):
    # Construct the expected audio timeline at sample resolution. Compare 20 ms energy
    # envelopes in local blocks, tolerating encoder priming and frame rounding.
    keep=np.ones(len(src),bool)
    for a,b in cuts:
        keep[round(a*4000):round(b*4000)]=False
    def envelope(x):
        return 10*np.log10(1+(x[:len(x)//80*80].reshape(-1,80)**2).mean(axis=1))
    ref,out=envelope(src[keep]),envelope(dst)
    n=min(len(ref),len(out))
    require(n>60,"audio too short")
    block=150
    nblocks=(n-20)//block
    require(nblocks>0,"no comparable audio")
    target=ref[10:10+block*nblocks].reshape(nblocks,block)
    errors=[]
    for step in range(-9,10):
        test=out[10+step:10+step+block*nblocks].reshape(nblocks,block)
        errors.append(np.abs(target-test).mean(axis=1))
    best=np.min(errors,axis=0)
    return float(np.mean(best<5.5))

def picture_match(src,dst,cuts):
    t=(np.arange(len(dst),dtype=float)+.5)/PICTURE_FPS
    for a,b in cuts:t[t>=a-1e-7]+=b-a
    idx=np.rint(t*PICTURE_FPS-.5).astype(int)
    errors=[np.abs(src[np.clip(idx+s,0,len(src)-1)]-dst).mean(axis=1) for s in (-1,0,1)]
    return float(np.mean(np.min(errors,axis=0)<10))

def check(src,out,d,cuts):
    expected=d-sum(b-a for a,b in cuts)
    require(abs(media(out)-expected)<=.35,"video duration does not match report")
    audio=sound_match(decode(src,"audio"),decode(out,"audio"),cuts)
    require(audio>=.97,f"audio timeline mismatch ({audio:.3f})")
    video=picture_match(decode(src,"video"),decode(out,"video"),cuts)
    require(video>=.97,f"video timeline mismatch ({video:.3f})")
    return {"audio_fraction":round(audio,5),"video_fraction":round(video,5)}


def assess(src, folder, gtfile):
    gt=read(gtfile)
    truth=gt['segments']
    error=None
    cuts=[]
    try:
        cuts=parse(read(folder/'compression_report.json'),gt['duration'])
        check(src,folder/'compressed_video.mp4',gt['duration'],cuts)
        matches,unused=match_indices(truth,cuts)
    except (ValueError,KeyError,TypeError,IndexError,OverflowError,OSError,subprocess.SubprocessError) as ex:
        error=str(ex)[:200]
        matches,unused=[],set(range(len(truth)))
        cuts=[]
    assigned={i for i,_ in matches}
    tests=[{"name":f"reference_{i+1:02d}","status":"failed" if i in unused else "passed"}
           for i in range(len(truth))]
    tests.extend({"name":f"extra_cut_{i+1:02d}","status":"failed"}
                 for i in range(len(cuts)) if i not in assigned)
    h,m,e=len(matches),len(unused),len(cuts)-len(matches)
    score=h/(h+m+e)
    item=dict(task=gt["task"],hit=h,miss=m,extra=e)
    if error is not None:
        item["invalid"]=error
    details=dict(score=score,hit=h,miss=m,extra=e,items=[item])
    feedback=dict(correct_items=h,total_items=h+m+e,accuracy=score,tests=tests)
    return details,feedback


def save(folder, details, feedback):
    folder.mkdir(parents=True,exist_ok=True)
    def write(name,data):
        (folder/name).write_text(json.dumps(data,indent=2,ensure_ascii=False)+"\n",encoding="utf-8")
    write("intervals.json",details)
    write("accuracy.json",feedback)
    n,h=feedback['total_items'],feedback['correct_items']
    summary=dict(tests=n,passed=h,failed=n-h,pending=0,skipped=0,other=0,start=0,stop=0)
    tests=[dict(t,duration=0) for t in feedback["tests"]]
    write("ctrf.json",dict(results=dict(tool=dict(name="video-silence-remover"),summary=summary,tests=tests)))
    (folder/"reward.txt").write_text(str(details["score"])+"\n",encoding="ascii")


if __name__=="__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("--input",type=Path,default=Path("/root/data/input_video.mp4"))
    parser.add_argument("--submission",type=Path,default=Path("/root"))
    parser.add_argument("--logs",type=Path,default=Path("/logs/verifier"))
    args=parser.parse_args()
    gtfile=Path(__file__).with_name("expected_output.json")
    save(args.logs,*assess(args.input,args.submission,gtfile))
