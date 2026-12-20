"""Local nonparametric regression on luminance and edge contrast. No resampling."""
from io import BytesIO
from pathlib import Path
import numpy as np
import cv2 as cv
from PIL import Image
import pypdfium2 as pdf
import library

MODEL=np.load(Path(__file__).with_name('edge-model.npy'),allow_pickle=False)

def enhance(image,strength):
    rgb=np.asarray(image.convert('RGB'))
    g=cv.cvtColor(rgb,cv.COLOR_RGB2GRAY)
    key=g.astype(np.int32)*512+255-cv.GaussianBlur(g,(0,0),.95)
    delta=np.rint(MODEL.ravel()[key]*(strength/100)).astype(np.int16)
    # Preserve light/dark membership even for very faint or narrow markings.
    delta=np.where(g<128,np.minimum(delta,127-g.astype(np.int16)),np.maximum(delta,128-g.astype(np.int16)))
    out=np.clip(rgb.astype(np.int16)+delta[:,:,None],0,255).astype(np.uint8)
    changed=(cv.cvtColor(out,cv.COLOR_RGB2GRAY)<128)!=(g<128)
    out[changed]=rgb[changed]
    return Image.fromarray(out)

def objects(page):
    images=page.get_objects(filter=[pdf.raw.FPDF_PAGEOBJ_IMAGE],max_depth=1)
    for obj in sorted(images,key=lambda o:-o.get_bounds()[3]):
        w,h=obj.get_px_size()
        if w>=500 and h>=60 and w*h<=30000000:
            yield obj

def original(obj):
    bitmap=obj.get_bitmap()
    return bitmap.to_pil().convert('RGB')

def process(payload,preview):
    strength=payload['strength']
    if type(strength)!=int or not (0 if preview else 1)<=strength<=100:raise ValueError('Choose a strength from 1 to 100.')
    with library.guard:
        path,expected=next(iter(library.selected([payload]).values()))
        with pdf.PdfDocument(path) as doc:
            if preview:
                index=int(payload['page'])
                if not 0<=index<len(doc):raise ValueError('Choose a page in this PDF.')
                page=doc[index]
                images=list(objects(page))
                if images:
                    obj=images[0]
                    src=original(obj)
                    result=enhance(src,strength).convert('L') if strength else src
                    buf=BytesIO()
                    result.save(buf,'PNG')
                    return buf.getvalue()
                raise ValueError('No score image on this page. Choose another page or a video capture PDF.')
            count=0
            for page in doc:
                images=list(objects(page))
                for obj in images:
                    enhanced=enhance(original(obj),strength)
                    bitmap=pdf.PdfBitmap.from_pil(enhanced.convert('L'))
                    try:obj.set_bitmap(bitmap,[page])
                    finally:bitmap.close()
                    count+=1
                if images:page.gen_content()
                page.close()
            if not count:raise ValueError('Choose a PDF made from video captures.')
            buf=BytesIO()
            doc.save(buf)
        if library.revision(path)!=expected:raise ValueError('This PDF changed. Refresh your library.')
        source=library.source_url(path)
        title=path.stem[:88]+' - Sharpened '+str(strength)
        saved=library.save(buf.getvalue(),title,source.split('=')[-1] if source else None)
        return dict(saved=saved.stem)
