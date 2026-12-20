"""Process public YouTube playlists sequentially, independent of the review editor."""
from urllib.parse import urlsplit,parse_qs
from pathlib import Path
import re,threading,tempfile,shutil
import cv2 as cv
import numpy as np
import library,score,duplicates,json

def playlist_id(link):
    u=urlsplit(link.strip())
    if u.hostname in ('youtube.com','www.youtube.com','m.youtube.com','music.youtube.com','youtu.be'):
        key=parse_qs(u.query).get('list',[''])[0]
        if re.fullmatch(r'[A-Za-z0-9_-]{2,120}',key):return key
    raise ValueError('Use a YouTube playlist URL containing list=…')

def videos(key):
    from yt_dlp import YoutubeDL
    with YoutubeDL(dict(extract_flat='in_playlist',skip_download=True,quiet=True,
                        cachedir=False,ignoreerrors=True,lazy_playlist=True,
                        socket_timeout=25,retries=2)) as dl:
        info=dl.extract_info('https://www.youtube.com/playlist?list='+key,download=False)
        if not info:raise ValueError('Cannot read this playlist. Check that the link is accessible.')
        for v in info.get('entries',[]):
            if not v:yield (None,'Unavailable video');continue
            ident=v.get('id','')
            if not re.fullmatch(r'[\w-]{11}',ident or '',re.ASCII) or v.get('title') in ('[Private video]','[Deleted video]') or v.get('live_status') in ('is_live','is_upcoming') or v.get('availability') in ('private','premium_only','subscriber_only','needs_auth'):
                ident=None
            yield ident,v.get('title') or ident or 'Unavailable video'

def notation(path):
    g=cv.imdecode(np.frombuffer(path.read_bytes(),np.uint8),0)
    groups,_=score.staffs(g)
    if len(groups)!=2:return None
    a,b=groups
    d=(a[-1]-a[0])/4
    mask=(g<175).astype('uint8')
    # Long vertical strokes linking the two staves support a grand staff.
    joined=bool((mask[a[0]:b[-1]].mean(0)>.72).any())
    kernel=cv.getStructuringElement(cv.MORPH_ELLIPSE,(max(3,round(.56*d)),max(3,round(.45*d))))
    ink=cv.morphologyEx(mask,cv.MORPH_OPEN,kernel)
    blobs=cv.connectedComponentsWithStats(ink)[2][1:]
    heads=sum(1 for x,y,w,h,area in blobs if .7*d<=w<2.2*d and .52*d<h<2.3*d
              and x>g.shape[1]*.10 and area>.42*d*d
              and any(staff[0]-4*d<=y<=staff[-1]+4*d for staff in (a,b)))
    if heads>=3 and joined:return True
    return None if heads or joined else False

def classify(folder,items):
    if not items:return 'skip'
    strong=0
    uncertain=False
    for row in items:
        result=notation(folder/f"{row['id']}.png")
        if result is not True:
            row['issues'].append('Unclear piano notation. Check this capture before including it.')
            uncertain|=result is None
        elif row['keep']:strong+=1
        else:uncertain=True
    if not strong and not uncertain:return 'skip'
    if len(items)==1 and items[0].get('duration',0)>=30:
        items[0]['issues'].append('Only one system appeared throughout. Check for a preview or incomplete score.')
    if not strong or any(x['issues'] for x in items):return 'review'
    return 'save'

class Queue:
    def __init__(self,base,history=None):
        self.base=base
        self.guard=threading.RLock()
        self.rows=[]
        self.pending={}
        self.running=False
        self.stop=threading.Event()
        self.message=''
        self.thread=None
        self.history=history
        self.excerpts={}
        if history and history.exists():
            try:
                previous=json.loads(history.read_text(encoding='utf8'))
                for row in previous:
                    if row.get('status')=='Preview only' and row.get('url'):
                        self.excerpts[row['url']]=row.get('detail','Only an excerpt was shown.')
                    if row.get('status') not in ('Queued','Scanning','Review'):
                        self.append(row['title'],row['status'],**{k:v for k,v in row.items() if k not in ('index','title','status')})
                self.message='Last playlist import'
            except (ValueError,OSError,KeyError):pass

    def record(self):
        if self.history:
            with self.guard:
                tmp=self.history.with_suffix('.tmp')
                tmp.write_text(json.dumps(self.rows),encoding='utf8')
                tmp.replace(self.history)

    def status(self):
        with self.guard:
            return dict(running=self.running,message=self.message,rows=[r.copy() for r in self.rows])

    def add(self,links,limit,rate,region):
        keys=list(dict.fromkeys(playlist_id(line) for line in links.splitlines() if line.strip()))
        if not keys:raise ValueError('Paste at least one playlist URL.')
        with self.guard:
            if self.running:raise ValueError('A playlist is already running.')
            if not self.pending:self.rows.clear()
            self.running=True
            self.stop.clear()
            self.message='Reading playlists…'
            self.thread=threading.Thread(target=self.run,args=(keys,limit,rate,region),daemon=True)
            self.thread.start()

    def append(self,title,status,**fields):
        with self.guard:
            row=dict(index=len(self.rows),title=title,status=status,**fields)
            self.rows.append(row)
            return row

    def review(self,index):
        with self.guard:
            if index not in self.pending:raise ValueError('This item is no longer awaiting review.')
            return self.pending[index]

    def finish(self,index,saved=None):
        with self.guard:
            if index in self.pending:
                self.pending.pop(index)
                self.rows[index].update(status='Saved' if saved else 'Dismissed',saved=saved)
                self.record()

    def run(self,keys,limit,rate,region):
        try:
            known=duplicates.sources()
            seen=set(known)
            seen.update(r.get('url') for r in self.rows if r['status']=='Review')
            tasks=[]
            for key in keys:
                if self.stop.is_set():break
                try:
                    count=0
                    for video,title in videos(key):
                        if self.stop.is_set():break
                        count+=1
                        if not video:
                            self.append(title,'Unavailable');continue
                        url='https://www.youtube.com/watch?v='+video
                        if url in seen:
                            self.append(title,'Already listed',url=url,saved=known[url].stem if url in known else None);continue
                        if url in self.excerpts:
                            self.append(title,'Preview only',url=url,video=video,detail=self.excerpts[url]);continue
                        seen.add(url)
                        tasks.append(self.append(title,'Queued',url=url,video=video))
                        self.message=f'Reading playlists · {len(tasks)} new videos'
                    if not count:self.append(key,'Unavailable',detail='Empty or inaccessible playlist.')
                except Exception as exc:self.append(key,'Failed',detail=str(exc)[:220])
            for i,row in enumerate(tasks):
                if self.stop.is_set():
                    row.update(status='Stopped');continue
                self.process(row,i+1,len(tasks),limit,rate,region)
            self.message='Stopped' if self.stop.is_set() else 'Playlist scan complete'
        except Exception as exc:self.message='Queue error: '+str(exc)[:220]
        finally:
            with self.guard:self.running=False
            self.record()

    def process(self,row,i,total,limit,rate,region):
        def progress(msg):
            self.message=f'{i} of {total} · {msg}'
        folder=Path(tempfile.mkdtemp(dir=self.base))
        keep=False
        try:
            row.update(status='Scanning')
            progress('Opening video…')
            path,title,credit=score.fetch(row['url'],folder,progress,limit)
            entries=score.scan(path,folder,progress,rate,region)
            result=classify(folder,entries)
            same=duplicates.check(folder,entries,row['video']) if result!='skip' else None
            if same:row.update(status='Duplicate',saved=same,detail='Identical score already saved as '+same)
            elif result=='skip':row.update(status='No score detected')
            elif result=='review' or any(x['issues'] for x in entries):
                index=row['index']
                state=dict(status='done',items=entries,title=title,credit=credit,video=row['video'],batch=index)
                with self.guard:
                    self.pending[index]=(folder,state)
                    keep=True
                    row.update(status='Review',detail='Check flagged captures before saving.')
            else:
                progress('Saving PDF…')
                pdf=score.pdf(folder,[x['id'] for x in entries if x['keep']],title[:150],credit[:200])
                saved=library.save(pdf,title,row['video'])
                row.update(status='Saved',saved=saved.stem)
        except Exception as exc:
            row.update(status='Failed',detail=str(exc)[:250])
        finally:
            if keep:
                for file in folder.glob('source.*'):
                    try:file.unlink()
                    except OSError:pass
            else:shutil.rmtree(folder,ignore_errors=True)
