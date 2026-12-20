from pathlib import Path
import os, re, shutil
from urllib.parse import urlsplit, parse_qs
import cv2 as cv
import numpy as np
from printscore import pdf

def video_id(url):
    u = urlsplit(url.strip())
    host = u.hostname or ''
    if host == 'youtu.be':
        key = u.path[1:]
    elif host in ('youtube.com','www.youtube.com','m.youtube.com','music.youtube.com'):
        key = parse_qs(u.query).get('v',[''])[0] if u.path=='/watch' else u.path.split('/')[-1]
    else:
        raise ValueError('Paste a YouTube video link.')
    if not re.fullmatch(r'[a-zA-Z0-9_-]{11}',key):
        raise ValueError('This link has no video ID.')
    return key

def fetch(url, folder, progress,limit=1440):
    from yt_dlp import YoutubeDL
    key=video_id(url)
    def hook(d):
        total = d.get('total_bytes') or d.get('total_bytes_estimate')
        if total:
            progress(f"Downloading video  {min(100,100*d.get('downloaded_bytes',0)/total):.0f}%")
    opts = dict(format=f'bv[height<={limit}]/best[height<={limit}]',noplaylist=True,
                format_sort=['res','+size','+br'],format_sort_force=True,
                outtmpl=str(folder/'source.%(ext)s'),progress_hooks=[hook],
                quiet=True,noprogress=True,cachedir=False,windowsfilenames=True)
    node = shutil.which('node')
    if node:
        opts['js_runtimes']={'node':{'path':node}}
    with YoutubeDL(opts) as dl:
        info=dl.extract_info('https://www.youtube.com/watch?v='+key)
        return dl.prepare_filename(info),info['title'],info.get('uploader','')

def staffs(gray):
    # Horizontal opening suppresses notes and stems before measuring staff spacing.
    h,w=gray.shape
    line=cv.morphologyEx(gray,cv.MORPH_CLOSE,np.ones((1,max(8,w//65)),np.uint8))
    strength=(line<213).mean(axis=1)
    bright=(gray>210).mean(axis=1)
    peaks=[]
    for a,b in runs(strength>max(.28,.60*strength.max())):
        if b-a<=max(5,w//150):
            peaks.append(a+int(np.argmax(strength[a:b])))
    groups=[]
    for i,y in enumerate(peaks):
        if groups and y<=groups[-1][-1]: continue
        for end in peaks[i+4:i+8]:
            d=(end-y)/4
            if not 3<=d<=w/30: continue
            p=[min(peaks[i:i+8],key=lambda a:abs(a-y-j*d)) for j in range(5)]
            if max(abs(np.diff(p)-d))<=max(1.15,.22*d) and np.median(bright[y:end])>.55:
                groups.append(p)
                break
    return groups,bright

def runs(mask):
    return np.flatnonzero(np.diff(np.r_[False,mask,False].astype(int))).reshape(-1,2)

def systems(g,markers=False):
    groups,bright=staffs(g)
    i=0
    while i+1<len(groups):
        a,b=groups[i:i+2]
        d=(b[-1]-b[0]+a[-1]-a[0])/8
        if not 1.3*d<=b[0]-a[-1]<=19*d or abs((a[-1]-a[0])-(b[-1]-b[0]))>d:
            i+=1
            continue
        top,bot=a[0],b[-1]
        i+=2
        if np.mean(bright[top:bot]<.35)>.28: continue
        # Split adjacent systems in the least inked part of the intervening gap.
        def boundary(x,y):
            mid=x+int((y-x)*.41)
            r=int((y-x)*.28)
            return min(range(mid-r,mid+r+1),key=lambda j:1-bright[j]+.00015*abs(mid-j))
        lo=max(0,top-round(10*d))
        hi=min(len(g),bot+round(7*d))
        if i>2: lo=max(lo,boundary(groups[i-3][-1],top))
        if i<len(groups): hi=min(hi,boundary(bot,groups[i][0]))
        borders=[(x+lo,y+lo) for x,y in runs(bright[lo:hi]<.48) if y-x>=max(2,d*.4)]
        lo=max([lo]+[y for x,y in borders if y<=top])
        hi=min([hi]+[x for x,y in borders if x>=bot])
        # If the top edge crosses printed text, extend to a clear horizontal gap.
        if i==2 and lo>0 and np.any(g[lo]<180):
            lower=max(0,lo-round(10*d))
            white=np.all(g[lower:lo]>205,axis=1)
            gaps=[(x,y) for x,y in runs(white) if y-x>=d]
            if gaps:
                x,y=gaps[-1]
                edge=lower+(x+y)//2
                if np.min(bright[edge:lo])>.50: lo=edge
        # Compare the interior, so vertically moving margins do not create duplicates.
        core=cv.resize(g[top:bot+1],(640,120),interpolation=cv.INTER_AREA)
        ink=255-core
        ink=cv.subtract(ink,cv.morphologyEx(ink,cv.MORPH_OPEN,np.ones((1,30),np.uint8)))
        sig=cv.GaussianBlur(ink,(5,5),1).astype('float32')
        # Score edge clarity only within the staves. Never filter the saved pixels.
        interior=g[top:bot+1]
        edges=cv.Laplacian(interior,cv.CV_16S)
        sharpness=float(cv.meanStdDev(edges)[1][0,0])
        margins=float(min((top-lo)/d,5)+min((hi-bot)/d,5))
        result=(slice(lo,hi),sig,margins,sharpness)
        if markers:
            # Measure numbers often change even when a passage repeats verbatim.
            patch=g[max(0,top-round(4*d)):max(0,top-round(.5*d)),:g.shape[1]//10]
            marker=cv.resize(patch,(128,40),interpolation=cv.INTER_AREA)<165 if patch.size else None
            result+=(marker,)
        yield result

def changed_marker(a,b):
    if a is None or b is None:return False
    total=int(a.sum()+b.sum())
    return total>=30 and np.count_nonzero(a!=b)>max(12,.12*total)

def quality_checks(entries,folder,rate):
    """Conservative visual checks. Only flag gaps between detected passages."""
    typical=float(np.median([x['sharpness'] for x in entries if x['keep']] or [0]))
    last=-1
    previous=None
    for item in entries:
        issues=item['issues']=[]
        if not item['keep']:
            issues.append('Only seen once. Check whether to include it.')
            continue
        gap=item['time']-(last+1)/rate
        if last>=0 and gap>=3:
            issues.append(f'No readable staves for {gap:.0f} seconds before this passage. Check for missing music.')
        last=max(last,item['last'])
        if item['sharpness']<max(11,typical*.38):
            issues.append('Soft or low-contrast image. Check that small markings are readable.')
        img=cv.imdecode(np.frombuffer((folder/f"{item['id']}.png").read_bytes(),np.uint8),0)
        edges=[('top',img),('bottom',img[::-1]),('left',img.T),('right',img.T[::-1])]
        clipped=[]
        for name,edge in edges:
            # Require ink extending into the image, not just an isolated border.
            if np.count_nonzero((edge[0]<185)&(edge[1]<195)&(edge[2]<205))>=3:
                clipped.append(name)
        if clipped:
            issues.append('Ink touches the '+ ' and '.join(clipped)+' edge. Check for clipping.')
        if previous is not None:
            other,s=previous
            sig=item['comparison']
            diff=cv.norm(sig,s,cv.NORM_L1)/(float(sig.sum())+float(s.sum())+1)
            if diff<.14:
                issues.append(f"Very similar to the capture at {int(other['time']//60)}:{int(other['time']%60):02d}. Check for a duplicate.")
        previous=(item,item['comparison'])
    for item in entries:item.pop('comparison',None)

def scan(path,folder,progress=print,rate=3,region=(0,100)):
    import imageio_ffmpeg as ff
    reader=ff.read_frames(str(path),pix_fmt='rgb24',bits_per_pixel=24,
                          output_params=['-vf',f'fps={rate}'])
    entries=[]
    recent=[]
    try:
        meta=next(reader)
        w,h=meta['size']
        for n,raw in enumerate(reader):
            t=n/rate
            if n%rate==0: progress(f"Scanning  {int(t)} / {int(meta['duration'])} seconds")
            full=np.frombuffer(raw,np.uint8).reshape(h,w,3)
            offset=h*region[0]//100
            rgb=full[offset:h*region[1]//100]
            gray=cv.cvtColor(rgb,cv.COLOR_RGB2GRAY)
            recent=[item for item in recent if n-item['last']<=rate*1.5]
            for rows,sig,quality,sharpness,marker in systems(gray,markers=True):
                scores=[(cv.norm(sig,s,cv.NORM_L1)/(sig.sum()+s.sum()+1),j)
                        for j,item in enumerate(recent) if item['last']!=n
                        and not changed_marker(marker,item['marker']) for s in [item['sig']]]
                distance,j=min(scores,default=(1,0))
                if distance<.19:
                    item=recent[j]
                    item['last']=n
                    item['count']+=1
                    if quality<item['quality']-.1: continue
                    if quality<=item['quality']+.1 and sharpness<=item['sharpness']*1.01: continue
                else:
                    item=dict(sig=sig,marker=marker,last=n,count=1,id=len(entries),time=round(t,2))
                    entries.append(item)
                    recent.append(item)
                item['quality']=quality
                item['sharpness']=sharpness
                item['frame']=n
                item['comparison']=sig.astype(np.uint8)
                item['top']=int(rows.start)+offset
                item['frameHeight']=h
                crop=cv.cvtColor(rgb[rows],cv.COLOR_RGB2BGR)
                item['width']=crop.shape[1]
                item['height']=crop.shape[0]
                (folder/f"{item['id']}.png").write_bytes(cv.imencode('.png',crop)[1].tobytes())
                # Preserve the original frame temporarily so crops can expand too.
                frame=folder/f"frame-{n}.png"
                if not frame.exists():
                    frame.write_bytes(cv.imencode('.png',cv.cvtColor(full,cv.COLOR_RGB2BGR))[1].tobytes())
            # Release old comparison data.
            for item in entries:
                if item['last']<n-rate*2: item.pop('sig',None)
    finally:
        reader.close()
    for item in entries:
        item.pop('sig',None)
        item.pop('marker',None)
        item['keep']=item['count']>=2
        item['duration']=round(item['count']/rate,2)
    quality_checks(entries,folder,rate)
    return entries
