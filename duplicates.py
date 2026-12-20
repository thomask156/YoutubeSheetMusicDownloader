"""Compare ordered score images independently of titles, page breaks and video IDs."""
import hashlib,re
from pathlib import Path
import numpy as np
import cv2 as cv
import pypdfium2 as pdfium
import library,score
from PIL import Image

def signature(images):
    exact=hashlib.sha256()
    reduced=[]
    for rgb in images:
        # Compare the same full-resolution grayscale values that go into the PDF.
        gray=Image.fromarray(rgb).convert('L')
        exact.update(str(gray.size).encode())
        exact.update(gray.tobytes())
        g=cv.cvtColor(rgb,cv.COLOR_RGB2GRAY)
        staff,_=score.staffs(g)
        if len(staff)==2:
            g=g[staff[0][0]:staff[1][-1]+1]
        g=cv.resize(g,(384,96),interpolation=cv.INTER_AREA)
        ink=255-g
        ink=cv.subtract(ink,cv.morphologyEx(ink,cv.MORPH_OPEN,np.ones((1,24),np.uint8)))
        reduced.append(cv.GaussianBlur(ink,(5,5),1))
    if not reduced:return None
    return exact.hexdigest(),np.stack(reduced)

def captures(folder,entries):
    def read():
        for item in entries:
            if item['keep']:
                data=(folder/f"{item['id']}.png").read_bytes()
                yield cv.cvtColor(cv.imdecode(np.frombuffer(data,np.uint8),cv.IMREAD_COLOR),cv.COLOR_BGR2RGB)
    return signature(read())

def pdf_signature(path):
    cache=library.source_file(path).with_suffix('.gray.npz')
    if cache.exists():
        try:
            with np.load(cache,allow_pickle=False) as data:
                return (str(data['digest']),data['small']) if len(data['small']) else None
        except Exception:pass
    def images():
        with pdfium.PdfDocument(path) as doc:
            for page in doc:
                objects=sorted(page.get_objects(filter=[pdfium.raw.FPDF_PAGEOBJ_IMAGE]),key=lambda o:-o.get_bounds()[3])
                for obj in objects:
                    w,h=obj.get_px_size()
                    if w>=500 and w>h and w*h<=30000000:
                        bitmap=obj.get_bitmap()
                        yield np.asarray(bitmap.to_pil().convert('RGB'))
    result=signature(images())
    exact,small=result or ('',np.empty(0))
    cache.parent.mkdir(exist_ok=True)
    np.savez_compressed(cache,digest=exact,small=small)
    return result

def match(candidate):
    if not candidate:return None,None
    exact,frames=candidate
    possible=None
    with library.guard:
        for path in library.files().values():
            try:other=pdf_signature(path)
            except Exception:continue
            if not other:continue
            if other[0]==exact:return 'exact',path
            if len(frames)<2 or other[1].shape!=frames.shape:continue
            # Similar, but not byte-identical, music needs a human check.
            a=frames.astype('float32')
            b=other[1].astype('float32')
            distance=np.abs(a-b).sum((1,2))/(a.sum((1,2))+b.sum((1,2))+1)
            if distance.max()<.17 and distance.mean()<.085:possible=path
    return ('possible',possible) if possible else (None,None)

def check(folder,entries,video):
    if any(not item['keep'] for item in entries):return None
    kind,path=match(captures(folder,entries))
    if kind=='exact':
        with library.guard:
            if not path.exists():return None
            record=library.source_file(path).with_suffix('.aliases')
            with record.open('a',encoding='ascii') as f:f.write(video+'\n')
        return path.stem
    if kind=='possible':
        entries[0]['issues'].append('Possible duplicate of '+path.stem+'. Compare the arrangements before saving.')
    return None

def sources():
    known={}
    def priority(path):
        return (not re.search(r' - Sharpened \d+(?: \(\d+\))?$',path.stem),path.stat().st_mtime)
    for path in library.files().values():
        link=library.source_url(path)
        if link:
            if link not in known or priority(path)>priority(known[link]):
                known[link]=path
        file=library.source_file(path).with_suffix('.aliases')
        if file.exists():
            for v in file.read_text(encoding='ascii').splitlines():
                known.setdefault('https://www.youtube.com/watch?v='+v,path)
    return known
