import json, re, secrets, tempfile, threading, webbrowser, sys, traceback
from pathlib import Path
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import quote
import score,library,os
import playlists,mail_scores,duplicates
from io import BytesIO
from printscore import manual_crop

ROOT=Path(__file__).resolve().parent
PREFIX='/'+secrets.token_urlsafe(20)+'/'
state=dict(status='ready')
lock=threading.Lock()
scans={}
xml_exports={}

def open_external(target):
    if sys.platform=='darwin':
        import subprocess
        subprocess.Popen(['/usr/bin/open',target])
    elif sys.platform=='win32':os.startfile(target)
    else:
        import subprocess
        subprocess.Popen(['xdg-open',target])

def analyze(url,rate,region,source=None,limit=1440,review=False):
    global state,folder
    try:
        def progress(message): state.update(message=message)
        key=None if source else (score.video_id(url),rate,tuple(region),limit)
        if key and not review:
            existing=duplicates.sources().get('https://www.youtube.com/watch?v='+key[0])
            if existing:
                state=dict(status='existing',saved=existing.stem)
                return
        if key in scans:
            folder,previous=scans[key]
            state=dict(previous,message='Reused this session’s scan. No video transfer needed.')
            return
        folder=Path(tempfile.mkdtemp(dir=base))
        if source:
            title,credit='Piano score',''
        else:
            source,title,credit=score.fetch(url,folder,progress,limit)
        entries=score.scan(source,folder,progress,rate,region)
        if not entries:
            raise ValueError('No paired staves found. Try a clearer video with both hands shown in standard notation.')
        if key and not review:
            same=duplicates.check(folder,entries,key[0])
            if same:
                state=dict(status='existing',saved=same)
                return
        state=dict(status='done',items=entries,title=title,credit=credit,video=key[0] if key else None)
        if key: scans[key]=(folder,state.copy())
    except Exception as exc:
        traceback.print_exc()
        state=dict(status='error',message=re.sub(r'\x1b\[[0-9;]*m','',str(exc))[:650])
    finally:
        for file in [*folder.glob('source.*'),base/'source.video']:
            try: file.unlink()
            except OSError: pass
        lock.release()

class Handler(BaseHTTPRequestHandler):
    def log_message(self,*args): pass
    def respond(self,data,kind='application/json',filename=None):
        if kind=='application/json': data=json.dumps(data).encode()
        self.send_response(200)
        self.send_header('Content-Type',kind)
        self.send_header('Cache-Control','no-store')
        self.send_header('X-Content-Type-Options','nosniff')
        self.send_header('Content-Length',str(len(data)))
        if filename: self.send_header('Content-Disposition',"attachment; filename*=UTF-8''"+quote(filename,safe=''))
        self.end_headers()
        self.wfile.write(data)
    def do_GET(self):
        if not self.path.startswith(PREFIX): return self.send_error(404)
        route=self.path[len(PREFIX):].split('?')[0]
        if not route: return self.respond((ROOT/'index.html').read_bytes(),'text/html; charset=utf-8')
        if route=='state': return self.respond(state)
        if route=='queue': return self.respond(queue.status())
        if route=='library': return self.respond(library.listing())
        if route.startswith('musicxml/'):
            path=xml_exports.get(route.split('/',1)[1])
            if not path or not path.is_file() or path.is_symlink():return self.send_error(404)
            return self.respond(path.read_bytes(),'application/vnd.recordare.musicxml+xml',path.name)
        if route in ('library.css','library.js','crop.js','extras.js'):
            return self.respond((ROOT/route).read_bytes(),'text/css' if route.endswith('css') else 'text/javascript')
        match=re.fullmatch(r'(cover|read|copy)/([a-f0-9]{64})(?:/[^/]*)?',route)
        if match:
            action,key=match.groups()
            path=library.files().get(key)
            if not path:return self.send_error(404)
            if action=='cover':
                thumb=library.CACHE/(key+'.jpg')
                if not thumb.exists():return self.send_error(404)
                return self.respond(thumb.read_bytes(),'image/jpeg')
            return self.respond(path.read_bytes(),'application/pdf',path.name if action=='copy' else None)
        crop=re.fullmatch(r'frame/(\d{1,6})(?:/(\d{1,6},\d{1,6},\d{1,6},\d{1,6}))?\.png',route)
        if crop and state['status']=='done':
            index=int(crop[1])
            if index>=len(state['items']):return self.send_error(404)
            item=state['items'][index]
            if not crop[2]:
                return self.respond((folder/f"frame-{item['frame']}.png").read_bytes(),'image/png')
            try:
                image=manual_crop(folder,item,list(map(int,crop[2].split(','))))
            except ValueError:return self.send_error(400)
            buf=BytesIO()
            image.save(buf,format='PNG')
            return self.respond(buf.getvalue(),'image/png')
        if re.fullmatch(r'\d+\.png',route) and (folder/route).is_file():
            return self.respond((folder/route).read_bytes(),'image/png')
        self.send_error(404)
    def do_POST(self):
        global state,folder
        if not self.path.startswith(PREFIX) or self.headers.get('Origin',origin)!=origin:
            return self.send_error(403)
        route=self.path[len(PREFIX):]
        if route in ('batch','stop','dismiss','draft','send','archive','recycle-many','sharp-preview','sharpen','musicxml','musescore'):
            if self.headers.get('Origin')!=origin or self.headers.get_content_type()!='application/json':
                return self.send_error(403)
            try:
                length=int(self.headers.get('Content-Length','0'))
                if not 0<length<(4000000 if route in ('archive','recycle-many') else 100000):return self.send_error(400)
                payload=json.loads(self.rfile.read(length))
                if route=='musicxml':
                    import recognize
                    path=recognize.convert(payload)
                    token=secrets.token_urlsafe(20)
                    xml_exports[token]=path
                    return self.respond(dict(token=token,name=path.name))
                if route=='musescore':
                    import subprocess
                    path=xml_exports.get(payload['token'])
                    if not path or not path.is_file() or path.is_symlink():raise ValueError('The exported score is no longer available.')
                    editor=os.environ.get('PIANOPRESS_MUSESCORE')
                    if editor:subprocess.Popen([editor,str(path)])
                    else:open_external(str(path))
                    return self.respond(dict(opened=True))
                if route in ('sharp-preview','sharpen'):
                    import sharpen
                    preview=route=='sharp-preview'
                    result=sharpen.process(payload,preview)
                    return self.respond(result,'image/png') if preview else self.respond(result)
                if route=='recycle-many':
                    return self.respond(library.recycle_many(payload['files']))
                if route=='archive':
                    import shutil
                    with tempfile.TemporaryFile() as stream:
                        library.archive(payload['files'],stream,payload.get('optimize') is True)
                        self.send_response(200)
                        self.send_header('Content-Type','application/zip')
                        self.send_header('Content-Disposition','attachment; filename="PianoPress.zip"')
                        self.send_header('Cache-Control','no-store')
                        self.send_header('Content-Length',str(stream.tell()))
                        self.end_headers()
                        stream.seek(0)
                        try:shutil.copyfileobj(stream,self.wfile)
                        except ConnectionError:pass
                    return
                if route=='batch':
                    region=payload['region']
                    rate=int(payload['rate'])
                    if region not in ([0,100],[0,50],[50,100]) or rate not in (1,3,6):raise ValueError('Invalid scan settings.')
                    queue.add(payload['links'],1080 if payload.get('economy') else 1440,rate,region)
                elif route=='stop':queue.stop.set()
                elif route=='dismiss':queue.finish(int(payload['index']))
                elif route=='draft':
                    return self.respond(mail_scores.draft(payload),'message/rfc822','PianoPress.eml')
                elif route=='send':
                    if payload.get('confirm') is not True:raise ValueError('Confirm the email first.')
                    mail_scores.send(payload)
                return self.respond(dict(ok=True))
            except ValueError as exc:return self.respond(dict(error=str(exc)))
            except Exception:return self.respond(dict(error='Unable to complete this request. Refresh and try again.'))
        match=re.fullmatch(r'youtube/([a-f0-9]{64})',route)
        if match:
            if self.headers.get('Origin')!=origin:return self.send_error(403)
            path=library.files().get(match[1])
            url=library.source_url(path) if path else None
            if not url:return self.send_error(404)
            try: open_external(url)
            except OSError:return self.send_error(502)
            return self.respond(dict(opened=True))
        if route=='recycle':
            if self.headers.get('Origin')!=origin:return self.send_error(403)
            try:
                length=int(self.headers.get('Content-Length','0'))
                if not 0<length<1024:return self.send_error(400)
                entry=json.loads(self.rfile.read(length))
                library.recycle(entry['id'],entry['revision'])
            except (KeyError,TypeError,ValueError,OSError) as exc:
                return self.respond(dict(error=str(exc)))
            return self.respond(dict(removed=True))
        if route=='folder':
            library.SHELF.mkdir(exist_ok=True)
            open_external(str(library.SHELF))
            return self.respond({})
        if not lock.acquire(False): return self.send_error(409)
        release=True
        try:
            n=int(self.headers.get('Content-Length','0'))
            if route=='file':
                if n<=0:return self.send_error(400)
                source=base/'source.video'
                with source.open('wb') as stream:
                    while n:
                        piece=self.rfile.read(min(n,2**20))
                        if not piece: raise ValueError('Incomplete file.')
                        stream.write(piece)
                        n-=len(piece)
                params=json.loads(self.headers['X-Settings'])
            else:
                if not 0<n<500000: raise ValueError('Invalid input.')
                params=json.loads(self.rfile.read(n))
                source=None
            if route=='review':
                folder,state=queue.review(int(params['index']))
                self.respond(state)
            elif route in ('scan','file'):
                rate=int(params['rate'])
                region=params['region']
                if rate not in (1,3,6) or region not in ([0,100],[0,50],[50,100]): raise ValueError('Invalid scan settings.')
                state=dict(status='busy',message='Opening video…')
                limit=1080 if params.get('economy') else 1440
                threading.Thread(target=analyze,args=(params.get('url',''),rate,region,source,limit,bool(params.get('review'))),daemon=True).start()
                release=False
                self.respond(state)
            elif route=='pdf':
                ids=params['ids']
                if state['status']!='done' or not ids or len(ids)>len(state['items']): raise ValueError('Select systems first.')
                title=params['title'][:150].strip() or 'Piano score'
                fields={key:params.get(key,'')[:200] for key in ('tempo','arranger','notice')}
                if any(type(i) is not int or not 0<=i<len(state['items']) for i in ids):
                    raise ValueError('Invalid selection.')
                try:
                    data=score.pdf(folder,ids,title,params['credit'][:200],params['paper'],int(params['per']),
                                   crops=params.get('crops'),entries=state['items'],**fields)
                except Exception as exc:
                    traceback.print_exc()
                    return self.respond(dict(error=str(exc)))
                path=library.save(data,title,state.get('video'))
                if 'batch' in state:
                    queue.finish(state['batch'],path.stem)
                    state=dict(status='ready')
                self.respond(dict(saved=path.stem))
            else: self.send_error(404)
        except Exception as exc:
            traceback.print_exc()
            self.send_error(400,'Invalid request')
        finally:
            if release: lock.release()

if __name__=='__main__':
    with tempfile.TemporaryDirectory(prefix='pianopress-',ignore_cleanup_errors=True) as temp, ThreadingHTTPServer(('127.0.0.1',0),Handler) as server:
        base=folder=Path(temp)
        queue=playlists.Queue(base,library.ROOT/'playlist-history.json')
        origin='http://127.0.0.1:'+str(server.server_port)
        if '--desktop' in sys.argv:
            print(origin+PREFIX,flush=True)
            def watch():
                sys.stdin.readline()
                queue.stop.set()
                if queue.thread:queue.thread.join()
                with lock: server.shutdown()
            threading.Thread(target=watch,daemon=True).start()
        else:
            print('PianoPress is running. Leave this window open while working.\nPress Ctrl+C here to quit.\n'+origin+PREFIX,flush=True)
            if '--test' not in sys.argv: webbrowser.open(origin+PREFIX)
        try: server.serve_forever()
        except KeyboardInterrupt: pass
