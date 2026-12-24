"""Inspect possible cuts using the original soundtrack and recurring visual regions."""
import sys,subprocess
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[2]/'pause-detector'/'scripts'))
from speech import posterior,pauses,refine,handles
import numpy as np
from scipy.ndimage import uniform_filter,maximum_filter,minimum_filter

FPS=4
W,H=320,180

def decode(path,options):
    cmd=['ffmpeg','-nostdin','-v','error','-threads','2','-filter_threads','1','-i',str(path)]
    return subprocess.check_output(cmd+options+['-'])

def tiles(mask):
    return mask.reshape(H//10,10,W//10,10).sum(axis=(1,3))

def frames(path):
    raw=decode(path,['-an','-vf',f'fps={FPS},scale={W}:{H},format=gray','-f','rawvideo'])
    return np.frombuffer(raw,dtype=np.uint8).reshape(-1,H,W)

def material(fr):
    """Locate fixed surfaces across the whole recording without assuming an inset layout."""
    moving=np.zeros((H//10,W//10),int)
    for i in range(1,len(fr)):
        change=np.abs(fr[i].astype(np.int16)-fr[i-1])>28
        moving+=tiles(change)>5
    # Exclude frequently changing camera/person tiles, plus their immediate edge.
    stable=maximum_filter(moving/max(1,len(fr)-1),size=3)<.09
    return stable.repeat(10,0).repeat(10,1)

def inspect(fr,stable,a,b):
    start=max(0,int(a*FPS))
    stop=min(len(fr)-1,max(start+1,int(b*FPS)))
    start=min(start,stop)
    before=np.median(fr[max(0,start-1):start+1],axis=0)
    after=np.median(fr[stop:min(stop+2,len(fr))],axis=0)
    # New persistent contrast within a fixed panel is evidence of a reveal or writing.
    def edges(im):
        return maximum_filter(im,3)-minimum_filter(im,3)>55
    changed=np.abs(after-before)>40
    persistent=changed & stable & (edges(before)|edges(after))
    blocks=tiles(persistent)
    many=int((blocks>=5).sum())
    ink=int(persistent.sum())
    # A global camera switch can replace the background with no new teaching.
    wide=changed.mean()>.55
    same_surface=np.abs(uniform_filter(after,13)-uniform_filter(before,13))<30
    thin=int((persistent & same_surface).sum())
    # Dense new lines can change the local mean as well as the stroke pixels.
    # Require repeated, spatially separated edges for this second case.
    rows=np.count_nonzero(persistent.sum(axis=1)>=W*.08)
    cols=np.count_nonzero(persistent.sum(axis=0)>=4)
    dense=rows>=4 and cols>=W*.15 and ink>=.4*(changed & stable).sum()
    reveal=not wide and many>=5 and (thin>=55 or dense)
    # Inspect intervening frames too. A fine moving mark near stable text can be
    # a pointer, even if it disappears before the lecture resumes.
    static_edges=maximum_filter(edges(before),7) & stable
    peaks=[]; trace=[]
    for im in fr[start:stop+1]:
        d=(np.abs(im-before)>45) & stable
        peaks.append(int(d.sum()))
        trace.append(int((d & static_edges).sum()))
    pointer=sum(5<=v<=100 and v>.28*max(f,1) for v,f in zip(trace,peaks))>=3
    writing=thin>=18 and many>=2 and sum(n>=15 for n in trace)>=3 and not wide
    reason='reveal' if reveal else 'writing' if writing else 'pointer' if pointer else 'no_material_change'
    return dict(visual=reason,changed_tiles=many,stable_ink=ink,thin_ink=thin,peak=max(peaks),camera_switch=bool(wide))

def panels(fr, stable):
    """Separate persistent projected surfaces from a room and its audience."""
    from scipy.ndimage import label, find_objects
    samples=fr[::max(1,len(fr)//24)]
    typical=np.median(samples,axis=0)
    if (typical>200).mean()>.32 and stable.mean()>.55:
        return stable
    bright=uniform_filter(typical,11)>146
    labels,n=label(bright)
    panels=np.zeros_like(stable)
    for y,x in find_objects(labels):
        w,h=x.stop-x.start,y.stop-y.start
        if w<W*.17 or h<H*.17 or not .82<w/h<2.65:continue
        if bright[y,x].mean()>.70 and stable[y,x].mean()>.55:
            panels[y,x]=True
    return panels & stable if panels.mean()>.07 else None


def pose_detector():
    """Load the bundled CPU model lazily, in a private directory."""
    import tempfile,zipfile
    folder=Path(__file__).with_name('pose_assets')
    with tempfile.TemporaryDirectory() as stage:
        with zipfile.ZipFile(next(folder.glob('*.whl'))) as archive:
            for name in archive.namelist():
                if name.startswith('ai_edge_litert/') and name.endswith(('.py','.so')):
                    archive.extract(name,stage)
        sys.path.insert(0,stage)
        try:
            from ai_edge_litert.interpreter import Interpreter
            model=Interpreter(model_path=str(folder/'lightning.tflite'),num_threads=1)
            model.allocate_tensors()
        finally:
            sys.path.remove(stage)
    inp=model.get_input_details()[0]
    out=model.get_output_details()[0]['index']
    def infer(frame,cy,cx,extent):
        # The model takes a square. Keep the image aspect ratio and map every
        # prediction back to the same coordinate system as the board frames.
        side=(np.arange(192)+.5)/192-.5
        rows=np.floor((cy+side*extent)*len(frame)/H).astype(int)
        cols=np.floor((cx+side*extent)*frame.shape[1]/W).astype(int)
        ys=np.flatnonzero((rows>=0)&(rows<len(frame)))
        xs=np.flatnonzero((cols>=0)&(cols<frame.shape[1]))
        batch=np.zeros((1,192,192,3),dtype=inp['dtype'])
        batch[0,ys[:,None],xs]=frame[rows[ys,None],cols[xs]]
        model.set_tensor(inp['index'],batch)
        model.invoke()
        points=model.get_tensor(out)[0,0].copy()
        points[:,:2]=(points[:,:2]-.5)*extent+[cy,cx]
        points[(points[:,0]<0)|(points[:,0]>=H)|(points[:,1]<0)|(points[:,1]>=W),2]=0
        return points
    def predict(frame):
        whole=infer(frame,H/2,W/2,W)
        shoulders=whole[5:7]
        if shoulders[:,2].max()<.15:return whole
        cy,cx=shoulders[shoulders[:,2]>.14,:2].mean(axis=0)
        scale=body_size(whole,cy)
        side=np.clip(5.2*scale,92,W)
        if side>W*.91:return whole
        local=infer(frame,cy+.4*scale,cx,side)
        seen=local[5:7,2]>.16
        if not seen.any():return whole
        y,x=local[5:7,:2][seen].mean(axis=0)
        if np.hypot(y-cy,x-cx)>scale*.85:return whole
        # Keep the torso for tracking even when a close crop cuts off the hips.
        for k in range(13):
            if local[k,2]>whole[k,2] and (whole[k,2]<.20 or
                    np.linalg.norm(local[k,:2]-whole[k,:2])<scale*.8):
                whole[k]=local[k]
        return whole
    return predict


def body_size(points,cy):
    y,x,q=points.T
    return min(H*.56,max(10.,abs(x[5]-x[6]) if min(q[5:7])>.2 else 0.,
             abs(y[0]-cy)*1.5 if q[0]>.23 else 0.,
             *[.65*abs(y[k]-cy) if q[k]>.2 else 0. for k in (11,12)]))


def presenter(points,im):
    """Keep raised arms in the decision, but mask the moving person's outline."""
    y,x,q=points.T
    body=np.zeros((H,W),bool)
    shoulders=[i for i in (5,6) if q[i]>.2]
    if not shoulders:return body,False
    cy,cx=np.mean(points[shoulders,:2],axis=0)
    # Estimate scale using several measurements to handle profile views.
    size=body_size(points,cy)
    def mask(a,b,c,d):
        body[max(0,int(a)):max(0,int(b)),max(0,int(c)):max(0,int(d))]=True
    mask(cy-1.22*size,cy-.08*size,cx-.48*size,cx+.48*size)
    mask(cy-.18*size,H,cx-.74*size,cx+.74*size)
    active=False
    for s,e,w in ((5,7,9),(6,8,10)):
        arm=[i for i in (s,e,w) if q[i]>.18]
        if len(arm)>1:
            pad=.24*size
            mask(min(y[arm])-pad,max(y[arm])+pad,min(x[arm])-pad,max(x[arm])+pad)
        if q[w]<.15 or q[e]<.11:continue
        high=y[w]<cy-.15*size
        far=abs(x[w]-cx)>1.05*size and y[w]<cy+.42*size
        at_face=q[0]>.25 and np.hypot(x[0]-x[w],y[0]-y[w])<.48*size
        # For pointing, require nearby strokes. Also catch a first line on a blank board.
        r=int(.6*size+5)
        patch=im[max(0,int(y[w])-r):max(0,int(y[w])+r),max(0,int(x[w])-r):max(0,int(x[w])+r)]
        marks=patch.size>20 and np.count_nonzero((patch>115)&(patch-uniform_filter(patch,5)>22))>5
        writing_height=y[w]<cy+.3*size and y[e]<cy+.75*size
        if not at_face and (high or (marks and (far or writing_height))):active=True
    return body,active


def align(a,b,ma,mb):
    """Recover a translation from background texture, discarding unsupported matches."""
    from scipy.fft import rfft2,irfft2
    def texture(im,mask):
        t=im-uniform_filter(im,7)
        t[mask]=0
        return rfft2(t)
    cross=texture(b,mb)*np.conjugate(texture(a,ma))
    peak=irfft2(cross/np.maximum(1,np.abs(cross)))
    dy,dx=np.unravel_index(peak.argmax(),peak.shape)
    if dy>H//2:dy-=H
    if dx>W//2:dx-=W
    if peak.max()<.04 or abs(dy)>H*.45 or abs(dx)>W*.45:dy=dx=0
    warp=np.roll(a,(dy,dx),(0,1))
    valid=~(mb | np.roll(ma,(dy,dx),(0,1)))
    if dy>0:valid[:dy]=False
    if dy<0:valid[dy:]=False
    if dx>0:valid[:,:dx]=False
    if dx<0:valid[:,dx:]=False
    return warp,valid,int(dy),int(dx)


def taps(audio,a,b):
    """Count distinct short broadband attacks, ignoring speech at either edge."""
    from scipy.signal import find_peaks
    clip=audio[round((a+.10)*16000):round((b-.10)*16000)]
    if len(clip)<640:return 0
    frames=clip[:len(clip)//160*160].reshape(-1,160)
    high=np.sqrt((np.diff(frames,axis=1)**2).mean(axis=1)+1e-12)
    peaks,_=find_peaks(high,distance=10,height=max(4*np.median(high),.00025),
                       prominence=3*np.median(high),width=(.5,6))
    return int(len(peaks))


def activity(points,im):
    """Track actions relative to the shoulders so a pan is not a gesture."""
    y,x,q=points.T
    shoulders=[j for j in (5,6) if q[j]>.17]
    if not shoulders:return None
    cy,cx=points[shoulders,:2].mean(axis=0)
    unit=body_size(points,cy)
    ridge=(im>95)&(im-uniform_filter(im,5)>19)&(uniform_filter(im,13)<145)
    def marks(y0,x0,r):
        region=ridge[max(0,int(y0-r)):max(0,int(y0+r)),max(0,int(x0-r)):max(0,int(x0+r))]
        return region.size and np.count_nonzero(region)>max(6,.006*region.size)
    board=marks(cy,cx,1.8*unit)
    # A hand may disappear behind the lecturer. The elbow and its trajectory
    # still give evidence of work above the waist.
    back=max(q[:3])<.30 and board
    elbow=any(q[e]>.14 and y[e]<cy+.43*unit for e in (7,8))
    at_board=back and elbow
    hands={};targets={}
    detail=np.abs(im-uniform_filter(im,5))>19
    for w in (9,10):
        if q[w]<.13:continue
        dy,dx=(y[w]-cy)/unit,(x[w]-cx)/unit
        if abs(dx)>2.5 or abs(dy)>2.6:continue
        hands[w]=np.array([dy,dx])
        # Sample detail near the working end of the hand, excluding the wrist.
        # For a lowered hand, look below it for controls. For a reach, look
        # alongside it for a figure or object.
        radius=max(6,int(.55*unit))
        row,col=int(y[w]),int(x[w])
        y0=max(0,row+(2 if dy>.95 else -radius))
        x0=max(0,col-radius)
        patch=detail[y0:max(0,row+radius+1),x0:max(0,col+radius+1)]
        yy,xx=np.nonzero(patch)
        yy+=y0
        xx+=x0
        away=(yy-row)**2+(xx-col)**2>(.16*unit)**2
        targets[w]=set((yy[away]*W+xx[away]).tolist())
        contact=marks(y[w],x[w],max(10.,.65*unit))
        if contact and (abs(dx)>.93 and dy<.86 or back and dy<.35):at_board=True
    # A close view with a downward head turn and hands dropping to desk level
    # is a possible demonstration. Require a transition in the sequence below.
    face=q[0]>.2
    down=face and y[0]>cy-.42*unit
    below=any(v[0]>.95 for v in hands.values()) or (
          cy+unit*1.45>H and any(q[e]>.18 and y[e]>cy+.48*unit for e in (7,8)))
    return dict(cy=cy,cx=cx,unit=unit,back=bool(back),board=bool(board),
                work=bool(at_board),hands=hands,targets=targets,down=bool(down and below),face=bool(face))


def supported_action(track,impacts,desk):
    """Require the same wrist to work near a persistent target in one shot."""
    for p,r,s in zip(track,track[1:],track[2:]):
        if not (p and r and s):continue
        if any(np.hypot(a['cy']-b['cy'],a['cx']-b['cx'])>.30*a['unit']
               or not .75<b['unit']/a['unit']<1.33 for a,b in ((p,r),(r,s))):continue
        common=p['hands'].keys()&r['hands'].keys()&s['hands'].keys()
        for w in common:
            points=np.array([a['hands'][w] for a in (p,r,s)])
            steps=np.linalg.norm(np.diff(points,axis=0),axis=1)
            if steps.max()>.90:continue
            # Evidence outside the moving wrist must stay put. A single desk
            # edge or a sleeve moving with the arm is not a teaching target.
            target=p['targets'][w]&r['targets'][w]&s['targets'][w]
            if len(target)<10:continue
            yy,xx=np.divmod(list(target),W)
            if np.ptp(xx)<.25*r['unit'] or np.ptp(yy)<.12*r['unit']:continue
            if desk:
                if not all(a['down'] for a in (p,r,s)) or np.min(points[:,0])<=.95:continue
                if steps.sum()>.10 or (impacts>=2 and steps.sum()>.04):
                    return True
                continue
            if np.max(points[:,0])>=.65 or steps.min()<.06:continue
            if np.min(abs(points[:,1]))>.85:return True
            if len(common)==2:
                span=[np.linalg.norm(a['hands'][9]-a['hands'][10]) for a in (p,r,s)]
                if min(span)>.30 and np.ptp(span)>.12:return True
    return False


def interaction(track,impacts):
    """Look for coordinated actions within one continuous camera view."""
    flags=[]
    for p,r in zip(track,track[1:]):
        if p is None or r is None:continue
        step=np.hypot(p['cy']-r['cy'],p['cx']-r['cx'])/p['unit']
        if step>.55 or not .65<r['unit']/p['unit']<1.55:continue
        common=p['hands'].keys()&r['hands'].keys()
        demo=pointer=False
        if len(common)==2:
            left,right=p['hands'][9],p['hands'][10]
            apart=np.linalg.norm(left-right)
            closing=abs(apart-np.linalg.norm(r['hands'][9]-r['hands'][10]))
            demo=max(left[0],right[0])<.65 and apart>.30 and closing>.06
        for w in common:
            dy,dx=r['hands'][w]
            travel=np.linalg.norm(p['hands'][w]-r['hands'][w])
            if .10<travel<.90 and dy<.54 and abs(dx)>.85 and step<.30:
                pointer=True
        flags.append((p['work'] and r['work'],p['down'] and r['down'],pointer,demo,
                      p['back'] and r['back'] and step<.30,p['board'] and r['board']))
    if not flags:return None
    writing,desk,extend,demo,back,board=np.sum(flags,axis=0)
    if writing>=2 or (writing and impacts>=2):return 'board_contact'
    if impacts>=3 and board>=2 and back>=1:return 'chalk_activity'
    if desk>=2 and any(t and t['face'] and not t['down'] for t in track):
        if supported_action(track,impacts,desk=True):return 'desk_operation'
    if demo>=2 or extend>=2:
        if supported_action(track,impacts,desk=False):return 'demonstration'
    return None


def new_screen(fr,start,end):
    """Only a newly visible teaching surface counts, not the cut away from it."""
    # Include the previous moment to catch a reveal right at the onset.
    clips=fr[max(start-2,0):end+1]
    lit=(clips>205).mean(axis=(1,2))>.23
    enters=np.flatnonzero(~lit[:-1]&lit[1:])+1
    for j in enters:
        if j+1>=len(lit) or not lit[j+1]:continue
        screen=clips[j+1].astype(np.float32)
        text=maximum_filter(screen,5)-screen>55
        if text.sum()<W*H*.003:continue
        prior=fr[max(0,start-90*FPS):start:2]
        for old in prior[::-1]:
            if (old>205).mean()<=.23:continue
            if (np.abs(screen-old)[text]>40).mean()<.08:break
            return True
        else:return True
    return False


def board(fr,rgb,model,a,b,impacts=0):
    start=min(len(fr)-1,max(0,int(a*FPS)))
    end=min(len(fr)-1,int(b*FPS))
    times=np.unique(np.linspace(start,end,min(36,end-start+1)).round().astype(int))
    imgs=fr[times].astype(np.float32)
    slides=np.mean(imgs>205,axis=(1,2))>.23
    enter=new_screen(fr,start,end)
    if slides.all():
        result=inspect(fr,np.ones_like(fr[0],bool),a,b)
        if enter:result['visual']='reveal'
        return result
    masks=[];hands=[];people=[];near_board=[];track=[]
    for i,im,slide in zip(times,imgs,slides):
        pose=np.zeros((17,3)) if slide else model(rgb[i])
        mask,lift=presenter(pose,im)
        masks.append(mask)
        hands.append(lift)
        people.append(pose)
        track.append(None if slide else activity(pose,im))
        # A lecturer facing away can hide the chalk and both wrists. Look for
        # board texture near the shoulders, also when the person's back is visible.
        y,x=np.where(maximum_filter(mask,size=21)&~mask)
        near_board.append(bool(len(y) and np.count_nonzero((im[y,x]>100)&
                          (im[y,x]-uniform_filter(im,5)[y,x]>20))>12))
    # Require persistent new bright strokes against the same board, away from the
    # lecturer. Adjacent and longer baselines cover tracking shots and brief occlusion.
    peak=blocks=0
    pull=writing=False
    reveal=enter
    ink_frames=set()
    shifts=0
    for i in range(len(times)-2):
        # Compare the visible board on both sides of a longer occlusion too.
        targets={i+1,min(i+5,len(times)-2)}
        if i==0:targets.add(len(times)-2)
        for j in sorted(targets):
            if slides[i] and slides[j]:
                if slides[i:j+2].all():
                    reveal |= inspect(fr,np.ones_like(fr[0],bool),times[i]/FPS,times[j]/FPS)['visual']=='reveal'
                continue
            if slides[i:j+2].any():continue
            src,ok,dy,dx=align(imgs[i],imgs[j],masks[i],masks[j])
            dest=imgs[j]
            ok &= (src>22)&(dest>22)
            if ok.sum()<H*W*.11 or (np.abs(src[ok]-dest[ok])>26).mean()>.23:continue
            # A camera tilt moves the lecturer as well. Look for board movement
            # relative to the lecturer and evidence of a physical reach.
            if abs(dy)>H*.08 and abs(dx)<4 and np.count_nonzero(ok & (dest>150))>80:
                if any(hands[i:j+1]) or any(t and t['back'] for t in track[i:j+1]):pull=True
            # Reject cuts and zooms, even when the mean wall colour is unchanged.
            # Existing strokes should remain registered on the same surface.
            old=(src-uniform_filter(src,5)>22)&ok
            ridge=dest-uniform_filter(dest,5)
            if old.sum()>70 and np.mean(maximum_filter(ridge,5)[old]>12)<.63:
                shifts+=1
                continue
            surface=uniform_filter(dest,11)
            stroke=(dest>98)&(ridge>20)&(surface<145)
            aligned=uniform_filter((np.abs(dest-src)>25).astype('f'),13)<.25
            new=stroke&ok&aligned&(dest>maximum_filter(src,5)+24)
            if new.sum()<6:continue
            future,vis,_,_=align(imgs[j+1],dest,masks[j+1],masks[j])
            new &= vis & (maximum_filter(future,3)>dest-36)
            count=int(new.sum())
            n=int((tiles(new)>=3).sum())
            peak=max(peak,count)
            blocks=max(blocks,n)
            # Diffuse changes across the room are usually a zoom or a scene change.
            if 1<=n<=20 and 7<=count<=340:
                yy,xx=np.where(new)
                if np.std(xx)>=W*.11 or np.std(yy)>=H*.12:continue
                # A new mark in a room corner or the audience cannot be
                # justified by an unrelated moving hand on the other side.
                wrists=[p[k] for p in people[i:j+1] for k in (9,10) if p[k,2]>.15]
                contact=any(np.hypot(y-np.median(yy),x-np.median(xx))<H*.24
                            for y,x,_ in wrists)
                if contact and (any(hands[i:j+1]) or impacts>=2):
                    ink_frames.add(j)
                # For a stationary shot, test whether it was the lecturer who
                # covered this particular piece of the board between sightings.
                if j>i+1 and abs(dx)+abs(dy)<=2 and n>=2 and count>=12:
                    covered=np.any(masks[i+1:j],axis=0)
                    if np.mean(covered[yy,xx])>.60 and (impacts or any(
                            t and t['back'] for t in track[i:j+1])):
                        ink_frames.add(j)
                if not any(mask.any() for mask in masks[i:j+1]) and n>=2 and count>=22 and abs(dy)+abs(dx)<=1:
                    ink_frames.add(j)
    writing=bool(ink_frames)
    reach=any(p and q for p,q in zip(hands,hands[1:]))
    # Impact sounds support writing only in a board shot. A clap in the
    # audience, an isolated cough, or a desk tap should not protect a pause.
    if impacts>=3 and sum(near_board)>=3 and (any(hands) or impacts>=5):
        writing=True
    action=interaction(track,impacts)
    reason='reveal' if reveal else 'board_shift' if pull else 'writing' if writing else 'pointing_or_writing' if reach else action or 'no_material_change'
    return dict(visual=reason,thin_ink=peak,changed_tiles=blocks,arm_frames=sum(hands),frames=len(times),
                impacts=impacts,registered_ink_frames=len(ink_frames),rejected_transforms=shifts)


def scan(path):
    raw=decode(path,['-vn','-ac','1','-ar','16000','-f','s16le'])
    audio=np.frombuffer(raw,dtype='<i2').astype(np.float32)/32768
    prob=posterior(audio)
    length=len(audio)/16000
    gaps=[gap for a,b in pauses(prob,length) for gap in refine(audio,prob,a,b)]
    if not gaps:return []
    fr=frames(path)
    stable=panels(fr,material(fr))
    if stable is None:
        pose=pose_detector()
        # Decode colour only at candidate timestamps. Full-size crops can
        # otherwise dominate the memory budget on longer recordings.
        ids=sorted({i for a,b in gaps for i in range(int(a*FPS),min(int(b*FPS)+1,len(fr)))})
        spans=[(int(a*FPS),int(b*FPS)) for a,b in gaps]
        expr='+'.join(f'between(n,{a},{b})' for a,b in spans)
        raw=decode(path,['-an','-vf',f"fps={FPS},select='{expr}',scale={W}:{H},format=rgb24",
                         '-vsync','0','-f','rawvideo'])
        images=np.frombuffer(raw,dtype=np.uint8).reshape(-1,H,W,3)
        if len(images)!=len(ids):raise RuntimeError('Video frame alignment failed')
        rgb=dict(zip(ids,images))
    rows=[]
    for a,b in gaps:
        info=inspect(fr,stable,a,b) if stable is not None else board(fr,rgb,pose,a,b,taps(audio,a,b))
        # Short uncertain internal bursts are highlighted for follow-up.
        mids=prob[int(a/.032)+3:int(b/.032)-3]
        peak=float(max(mids,default=0))
        suspect=len(mids)>=4 and np.max(np.convolve(mids,[.25]*4,'valid'))>=.35
        decision='keep' if info['visual']!='no_material_change' or suspect else 'cut'
        if decision=='cut':a,b=handles(a,b,length)
        row=dict(start=round(a,3),end=round(b,3),duration=round(b-a,3),decision=decision,
                 speech_peak=round(peak,3),weak_speech=bool(suspect),**info)
        rows.append(row)
    print(f"Reviewed {len(rows)} gaps. See pause_review.json for speech and visual evidence.",flush=True)
    return rows
