"""16 kHz Silero VAD 6.3 inference in NumPy. See SILERO-LICENSE.txt.
Weights from https://pypi.org/project/silero-vad/6.3/ — no model download at runtime.
"""
from pathlib import Path
import os
os.environ["OPENBLAS_NUM_THREADS"]="1"
os.environ["MKL_NUM_THREADS"]="1"
os.environ["OMP_NUM_THREADS"]="1"
import numpy as np
from numpy.lib.stride_tricks import sliding_window_view
from scipy.special import expit


def posterior(audio):
    """One causal probability every 512 samples. Preserve state across chunks."""
    with np.load(Path(__file__).with_name('silero16.npz'),allow_pickle=False) as source:
        weights={k:source[k] for k in source.files}
    samples=np.asarray(audio,dtype=np.float32)
    padded=np.pad(samples,(64,(-len(samples))%512))
    windows=sliding_window_view(padded,576)[::512]
    basis=weights['stft.forward_basis_buffer'][:,0,:]
    wh=weights['decoder.rnn.weight_hh']
    wi=weights['decoder.rnn.weight_ih']
    bias=weights['decoder.rnn.bias_hh']+weights['decoder.rnn.bias_ih']
    head=weights['decoder.decoder.2.weight'].ravel()
    intercept=weights['decoder.decoder.2.bias'][0]
    cell=np.zeros(128,np.float32)
    h=cell.copy()
    probabilities=[]
    for first in range(0,len(windows),256):
        frames=np.pad(windows[first:first+256],((0,0),(0,64)),mode='reflect')
        frames=sliding_window_view(frames,256,axis=1)[:,::128,:]
        stft=frames.reshape(-1,256)@basis.T
        x=np.hypot(stft[:,:129],stft[:,129:]).reshape(-1,4,129)
        for layer,stride in enumerate((1,2,2,1)):
            name=f'encoder.{layer}.reparam_conv.'
            kernel=weights[name+'weight']
            b=weights[name+'bias']
            xf=sliding_window_view(np.pad(x,((0,0),(1,1),(0,0))),3,axis=1)[:,::stride]
            y=xf.reshape(-1,kernel.shape[1]*3) @ kernel.reshape(len(b),-1).T+b
            x=np.maximum(y,0).reshape(len(frames),-1,len(b))
        for v in x[:,0,:]@wi.T+bias:
            gates=v+wh@h
            i,f,g,o=gates.reshape(4,128)
            cell=expit(f)*cell+expit(i)*np.tanh(g)
            h=expit(o)*np.tanh(cell)
            probabilities.append(expit(head@np.maximum(h,0)+intercept))
    return np.asarray(probabilities)


def pauses(prob,audio_length,minimum=2.,on=.5,off=.35):
    """Measure silence between speech frames before reserving any editing handles."""
    step=512/16000
    speaking=False
    spans=[]
    # Rescue a soft syllable with sustained evidence across a small dip.
    # A single click with the same peak should leave the pause intact.
    signal=np.asarray(prob).copy()
    if len(signal)>=5:
        window=sliding_window_view(signal,5)
        weak=(window.mean(axis=1)>=off) & ((window>=off).sum(axis=1)>=3)
        for i in np.flatnonzero(weak):
            if window[i].max()<on:
                signal[i:i+5]=np.maximum(signal[i:i+5],on)
    for k,p in enumerate(signal):
        if p>=on:
            if not speaking:
                # Include a weak rising initial phoneme immediately before a
                # confirmed onset. The VAD operates on complete 32 ms frames.
                start=k
                if k and prob[k-1]>=.20 and prob[k-1]<p:start-=1
            speaking=True
            end=k+1
        elif speaking and p>=off:
            end=k+1
        if speaking and (k-end>=2 or k==len(signal)-1):
            if end-start>=3 or np.max(prob[start:end])>=.9:
                spans.append((start*step,min(audio_length,end*step)))
            speaking=False
    gaps=[]
    prev=0.
    for a,b in spans+[(audio_length,audio_length)]:
        if a-prev>minimum+1e-8:gaps.append((prev,a))
        prev=max(prev,b)
    return gaps


def harmonics(x):
    """Find sustained, non-stationary voiced sounds even with a weak VAD.

    Analyse 48 ms Hann frames at a 16 ms hop. Subtract the persistent noise
    spectrum and look for simultaneous pitch periodicity and several partials.
    Flat HVAC tones and short broadband impacts lack one of those cues.
    """
    step=256
    if len(x)<768:return []
    y=sliding_window_view(x,768)[::step]*np.hanning(768)
    hz=np.fft.rfftfreq(2048,1/16000)
    power=abs(np.fft.rfft(y,2048))**2
    power[:,(hz<85)|(hz>3600)]=0
    floor=np.median(power,axis=0)
    excess=np.maximum(power-2*floor,0)
    # Mild whitening prevents one strong narrow frequency dominating the test.
    corr=np.fft.irfft(np.sqrt(excess),axis=1)
    corr/=np.maximum(corr[:,:1],1e-9)
    lag=38+np.argmax(corr[:,38:188],axis=1)
    periodic=corr[np.arange(len(y)),lag]
    pitch=16000/lag
    partial=np.rint(hz[None,:]/pitch[:,None])
    near=(partial>=1)&(np.abs(hz[None,:]-partial*pitch[:,None])<35)
    n=np.arange(len(y))[:,None]
    bands=np.zeros((len(y),48))
    np.add.at(bands,(n,np.minimum(47,partial.astype(int))),near*excess)
    mass=excess.sum(axis=1)+1e-12
    rich=(bands>mass[:,None]*.03).sum(axis=1)>=3
    snr=mass/(floor.sum()+1e-10)
    ok=(periodic>.45)&rich&(snr>.4)&(bands.sum(axis=1)>.63*mass)
    idx=np.flatnonzero(ok)
    if not len(idx):return []
    answer=[]
    for group in np.split(idx,np.flatnonzero(np.diff(idx)>3)+1):
        if len(group)<4:continue
        smooth=np.abs(np.diff(np.log2(pitch[group])))<.2
        if np.count_nonzero(smooth)<max(2,.55*(len(group)-1)):continue
        # Use the signal itself as evidence, never a fixed duration of silence.
        answer.append((group[0]*step/16000,(group[-1]*step+768)/16000,
                       float(np.max(periodic[group])),len(group)))
    return answer


def brief_replies(times,raw,clean,frames,freqs,power,floor,a,b):
    """Confirm a short VAD event with consecutive voiced spectral frames."""
    # A causal VAD can peak a frame later after denoising. Require support
    # from both signals within the gap, even when just one frame is strong.
    from scipy.ndimage import maximum_filter1d
    inside=(times>a+.11)&(times<b-.11)
    u=maximum_filter1d(raw*inside,3)
    v=maximum_filter1d(clean*inside,3)
    peaks=np.flatnonzero(inside&(np.minimum(u,v)>.18)&(np.maximum(raw,clean)>.45))
    if not len(peaks):return []
    voice=(freqs>=125)&(freqs<=3500)
    noise=floor[voice]
    excess=np.maximum(power[voice]-2*noise,0)
    energy=excess.sum(axis=0)
    # A vowel distributes energy over multiple bands. Constant tones and
    # broadband clicks rarely sustain a similar spectrum across several frames.
    mass=excess/(energy+1e-16)
    bands=np.stack([x.sum(axis=0) for x in np.split(mass,
                   np.searchsorted(freqs[voice],[500,1500]))])
    coherent=np.r_[False,(np.sqrt(mass[:,1:]*mass[:,:-1]).sum(axis=0)>.70)]
    # Exclude diffuse broadband energy with no pronounced spectral peaks.
    concentrated=(mass*mass).sum(axis=0)>.04
    sound=coherent & concentrated & (energy>noise.sum()*.65) & ((bands>.05).sum(axis=0)>=2)
    sound&=(frames>a+.06)&(frames<b-.06)
    replies=[]
    for group in np.split(peaks,np.flatnonzero(np.diff(peaks)>3)+1):
        ix=np.flatnonzero(sound&(frames>=times[group[0]]-.20)&(frames<=times[group[-1]]+.12))
        for part in np.split(ix,np.flatnonzero(np.diff(ix)>2)+1):
            if len(part)<6 or frames[part[-1]]-frames[part[0]]<.04:continue
            # Limit the retained interval to the observed syllable.
            if np.min(abs(times[group,None]-frames[part]))>.10:continue
            replies.append((max(a,frames[part[0]]-.04),min(b,frames[part[-1]]+.05)))
    return replies


def refine(audio,prob,a,b,minimum=2.):
    """Listen again locally for short answers masked by a louder main speaker.

    Only use this second signal for detection. Do not change the delivered audio.
    Re-estimate the noise floor for each gap, leaving context for the recurrent VAD.
    """
    from scipy.signal import stft,istft
    sr=16000
    lo=max(0,round(a*sr)-sr)
    hi=min(len(audio),round(b*sr)+sr)
    x=audio[lo:hi]
    freqs,t,z=stft(x,fs=sr,nperseg=512,noverlap=384)
    center=(t+lo/sr>a+.1)&(t+lo/sr<b-.1)
    if not center.any():return [(a,b)]
    power=np.abs(z)**2
    floor=np.median(power[:,center],axis=1,keepdims=True)
    gain=np.sqrt(np.clip(1-1.5*floor/(power+1e-12),.04,1))
    gain[(freqs<105)|(freqs>6500)]=0
    _,clean=istft(z*gain,fs=sr,nperseg=512,noverlap=384)
    interior=clean[round(a*sr)-lo:round(b*sr)-lo]
    scale=np.quantile(np.abs(interior),.98)
    if scale<1e-5:return [(a,b)]
    p=posterior(np.clip(clean*min(32.,.15/scale),-1,1))
    times=(np.arange(len(p))+.5)*.032+lo/sr
    raw=np.interp(times,(np.arange(len(prob))+.5)*.032,prob)
    inside=(times>a+.11)&(times<b-.11)
    # Reject isolated impacts. Retain an independent, sustained voicing event
    # or a shorter syllable corroborated by both decodes.
    voiced=inside&((p>.6)|((p>.3)&(raw>.25)))
    indexes=np.flatnonzero(voiced)
    answers=[]
    for cluster in np.split(indexes,np.flatnonzero(np.diff(indexes)>3)+1):
        if not len(cluster):continue
        if not ((len(cluster)>=5 and p[cluster].max()>.86) or
                (len(cluster)>=3 and raw[cluster].max()>.4 and p[cluster].max()>.55)):
            continue
        start=times[cluster[0]]-.032
        end=times[cluster[-1]]+.032
        answers.append((start,end))
    for start,end,strength,n in harmonics(x[round(a*sr)-lo:round(b*sr)-lo]):
        start+=a
        end+=a
        evidence=(times>=start-.07)&(times<=end+.07)&(times>a+.045)&(times<b-.045)
        if not evidence.any():continue
        secondary=np.maximum(raw[evidence],p[evidence])
        if not (secondary.max()>.14 or (strength>.54 and n>=6)):continue
        # Extend through an unvoiced consonant next to the vowel. Constrain
        # the extension with the short-term speech evidence at each edge.
        supported=times[evidence][secondary>.11]
        if len(supported):
            start=min(start,supported[0])
            end=max(end,supported[-1])
        answers.append((max(a,start-.035),min(b,end+.045)))
    # Only add short events missed by the established speech passes.
    for start,end in brief_replies(times,raw,p,t+lo/sr,freqs,power,floor,a,b):
        if not any(start<y and x<end for x,y in answers):
            answers.append((start,end))
    gaps=[]
    cursor=a
    for start,end in sorted(answers):
        if start-cursor>minimum:gaps.append((float(cursor),float(start)))
        cursor=max(cursor,end)
    if b-cursor>minimum:gaps.append((float(cursor),float(b)))
    return gaps


def handles(a,b,stop,minimum=2.):
    """Avoid clipping syllables, without turning a qualifying cut into a short one."""
    pad=min(.030,max(0.,(b-a-minimum-.004)/2))
    return (a+pad if a>0 else a,b-pad if b<stop else b)
