"""Persistent, local PDF shelf. Only files inside Scores are addressable."""
from pathlib import Path
import re,hashlib,threading,os,sys
import pypdfium2 as pdfium

ROOT=Path(os.environ.get('PIANOPRESS_HOME',Path.home()/'PianoPress')).expanduser().resolve()
ROOT.mkdir(parents=True,exist_ok=True)
SHELF=ROOT/'Scores'
CACHE=ROOT/'Previews'
guard=threading.RLock()

def selected(entries):
    if not isinstance(entries,list) or not entries:
        raise ValueError('Select at least one PDF.')
    available=files()
    result={}
    for item in entries:
        key=item['id']
        path=available.get(key)
        if not path or key in result or revision(path)!=item['revision']:
            raise ValueError('The selection changed. Refresh the library and select the PDFs again.')
        result[key]=(path,item['revision'])
    return result

def optimized_copy(path):
    from io import BytesIO
    from sharpen import objects,original
    out=BytesIO()
    with pdfium.PdfDocument(path) as doc:
        changed=False
        for page in doc:
            images=list(objects(page))
            for obj in images:
                bitmap=pdfium.PdfBitmap.from_pil(original(obj).convert('L'))
                try:obj.set_bitmap(bitmap,[page])
                finally:bitmap.close()
            if images:
                page.gen_content()
                changed=True
            page.close()
        if changed:doc.save(out)
    if 0<out.tell()<path.stat().st_size:return out.getvalue()
    return None

def archive(entries,stream,optimize=False):
    import zipfile
    with guard,zipfile.ZipFile(stream,'w') as bundle:
        for path,expected in selected(entries).values():
            data=optimized_copy(path) if optimize else None
            if data:bundle.writestr(path.name,data)
            else:bundle.write(path,path.name)
            if revision(path)!=expected:
                raise ValueError('A PDF changed during download. Refresh and try again.')

def recycle_many(entries):
    with guard:
        targets=selected(entries)
        failed=[]
        for key,(path,expected) in targets.items():
            try:recycle(key,expected)
            except (OSError,ValueError):failed.append(path.name)
        return dict(removed=len(targets)-len(failed),failed=failed)

def revision(p):
    stat=p.stat()
    return f'{stat.st_ino}-{stat.st_mtime_ns}-{stat.st_size}'

def source_file(p):
    # Bind to the actual file rather than its editable display name.
    return SHELF/'.sources'/(revision(p)+'.txt')

def remember_source(p,video):
    if not re.fullmatch(r'[A-Za-z0-9_-]{11}',video):
        raise ValueError('Invalid YouTube video ID.')
    dest=source_file(p)
    dest.parent.mkdir(exist_ok=True)
    dest.write_text(video,encoding='ascii')

def source_url(p):
    try:
        video=source_file(p).read_text(encoding='ascii').strip()
    except (OSError,UnicodeError):
        return None
    if re.fullmatch(r'[A-Za-z0-9_-]{11}',video):
        return 'https://www.youtube.com/watch?v='+video
    return None

def recycle(key,expected):
    from send2trash import send2trash
    with guard:
        path=files().get(key)
        if not path or revision(path)!=expected:
            raise ValueError('This PDF changed or moved. Refresh the library and try again.')
        send2trash(str(path))
        for ext in ('.jpg','.txt'):
            try: (CACHE/(key+ext)).unlink(missing_ok=True)
            except OSError: pass

def files():
    return {hashlib.sha256(p.name.encode()).hexdigest():p for p in SHELF.glob('*.pdf')
            if p.is_file() and not p.is_symlink() and p.resolve().parent==SHELF.resolve()}

def save(data,title,video=None):
    SHELF.mkdir(exist_ok=True)
    clean=re.sub(r'[<>:"/\\|?*\x00-\x1f]',' ',title)
    clean=' '.join(clean.split())[:110].strip(' .') or 'Piano score'
    if re.match(r'^(CON|NUL|PRN|AUX|COM\d|LPT\d)(\.|$)',clean,re.I):clean='Score '+clean
    with guard:
        for i in range(1,10000):
            name=clean+('' if i==1 else f' ({i})')+'.pdf'
            path=SHELF/name
            if path.is_symlink():continue
            if path.exists():
                if path.read_bytes()==data:
                    existing=source_url(path)
                    if not video or existing=='https://www.youtube.com/watch?v='+video:return path
                    if not existing:
                        remember_source(path,video)
                        return path
                continue
            with path.open('xb') as f:f.write(data)
            if video:remember_source(path,video)
            return path
    raise ValueError('Please use another score title.')

def listing():
    with guard:
        CACHE.mkdir(exist_ok=True)
        result=[]
        for key,p in files().items():
            try:
                stat=p.stat()
                thumb=CACHE/(key+'.jpg')
                meta=CACHE/(key+'.txt')
                if not (thumb.exists() and meta.exists() and thumb.stat().st_mtime_ns>=stat.st_mtime_ns):
                    with pdfium.PdfDocument(str(p)) as doc:
                        page=doc[0]
                        bitmap=page.render(scale=min(650/page.get_width(),850/page.get_height()))
                        bitmap.to_pil().convert('RGB').save(thumb,quality=91)
                        meta.write_text(str(len(doc)))
                pages=int(meta.read_text())
            except Exception:
                pages=0
            result.append(dict(id=key,revision=revision(p),title=p.stem,pages=pages,source=source_url(p),modified=int(p.stat().st_mtime*1000)))
        return sorted(result,key=lambda x:-x['modified'])
