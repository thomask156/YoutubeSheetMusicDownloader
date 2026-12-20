"""Lay out full-resolution grayscale video crops using staff locations for alignment only."""
import os
from pathlib import Path
from io import BytesIO
import numpy as np
import cv2 as cv
from PIL import Image
from reportlab.pdfgen.canvas import Canvas
from reportlab import rl_config
from reportlab.lib.pagesizes import A4, letter
from reportlab.lib.utils import ImageReader
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont

# Write binary Flate streams directly, avoiding ASCII85 expansion.
rl_config.useA85=0

def prepare(rgb):
    g=cv.cvtColor(rgb,cv.COLOR_RGB2GRAY)
    h,w=g.shape
    # Measure staff coordinates on a separate copy. Keep the entire RGB crop.
    # Align on the actual staff, ignoring the brace and left-hand labels.
    ys=np.where((g<205).mean(1)>.38)[0]
    left,right=0,w
    if len(ys)>=8:
        spans=[]
        for row in g[ys]:
            ends=np.flatnonzero(np.diff(np.r_[False,row<215,False].astype(int))).reshape(-1,2)
            spans.append(max(ends,key=lambda r:r[1]-r[0]))
        a,b=np.median(spans,axis=0).astype(int)
        if b-a>.48*w: left,right=int(a),int(b)
    return left,right-left,int(ys[0]) if len(ys) else 0

def manual_crop(folder,item,box):
    if not isinstance(box,list) or len(box)!=4 or any(type(v) is not int for v in box):
        raise ValueError('Invalid crop.')
    x,y,right,bottom=box
    if not (0<=x<=right-24 and right<=item['width'] and 0<=y<=bottom-24 and bottom<=item['frameHeight']):
        raise ValueError('Keep the crop inside the original frame.')
    with Image.open(folder/f"frame-{item['frame']}.png") as src:
        return src.crop(tuple(box)).convert('RGB')

def pdf(folder,ids,title,credit='',paper='Letter',per=4,tempo='',arranger='',notice='',crops=None,entries=None):
    if not ids or not 1<=per<=6: raise ValueError("Select systems and a page limit from 1 to 6.")
    W,H=A4 if paper=='A4' else letter
    buf=BytesIO()
    c=Canvas(buf,pagesize=(W,H),pageCompression=1,invariant=1)
    c.setTitle(title)
    c.setAuthor(' / '.join(filter(None,[credit,arranger])))
    def label(text,x,y,size,face='Times-Roman',align='left',limit=None):
        text=''.join(ch for ch in text if ord(ch)<65536).strip()
        if not text: return
        fontfile={'Times-Italic':'palai.ttf','Times-Roman':'pala.ttf','Times-Bold':'palab.ttf'}[face]
        local=Path(os.environ.get('WINDIR','C:/Windows'))/'Fonts'/fontfile
        if local.exists():
            if fontfile not in pdfmetrics.getRegisteredFontNames():
                pdfmetrics.registerFont(TTFont(fontfile,str(local)))
            face=fontfile
        size=min(size,size*(limit or W-86)/max(1,c.stringWidth(text,face,size)))
        c.setFont(face,size)
        {'center':c.drawCentredString,'left':c.drawString,'right':c.drawRightString}[align](x,H-y,text)

    def load(i):
        if crops and str(i) in crops:
            return manual_crop(folder,entries[i],crops[str(i)])
        with Image.open(folder/f'{int(i)}.png') as src:
            return src.convert('RGB')
    dims=[]
    anchors=[]
    for i in ids:
        im=load(i)
        left,staff,first=prepare(np.asarray(im))
        dims.append((im.height,im.width,left,staff))
        anchors.append(first)
    start,end=55,W-43
    def scale(dim):
        h,w,left,staff=dim
        return min((end-start)/staff,(W-54)/w)
    heights=[dim[0]*scale(dim) for dim in dims]
    def area(p):
        return ((112 if arranger or tempo else 92) if p==0 else 45,H-(48 if p==0 and notice else 30))
    pages=[]
    for k,h in enumerate(heights):
        if not pages: pages.append([])
        page=pages[-1]
        top,bottom=area(len(pages)-1)
        if page and (len(page)>=per or sum(heights[j]+6 for j in page)+h>bottom-top):
            pages.append([])
        pages[-1].append(k)
    # Avoid a page turn for a single system when the last two can fit together.
    if len(pages)>1 and len(pages[-1])==1 and len(pages[-2])>=3:
        k=pages[-2][-1]
        top,bottom=area(len(pages)-1)
        if heights[k]+6+heights[pages[-1][0]]<=bottom-top:
            pages[-1].insert(0,pages[-2].pop())
    for p,page in enumerate(pages):
        if p==0:
            label(title,W/2,52,29,'Times-Italic','center')
            label(tempo,55,95,13,'Times-Bold',limit=W*.38)
            label(credit,end,76,12,align='right',limit=W-86)
            label(arranger,end,96,12,align='right',limit=W*.46)
            label(notice,W/2,H-27,11,align='center')
        else:
            label(str(p+1),43 if p%2 else end,30,12,align='left' if p%2 else 'right')
        top,bottom=area(p)
        # Space treble staves uniformly, reserving space for protruding ink.
        free=bottom-top-sum(heights[k] for k in page)
        span=min(free,56*(len(page)-1))+sum(heights[k] for k in page[:-1])
        anchor=lambda k: anchors[k]*scale(dims[k])
        baseline=top+anchor(page[0])
        step=(span+anchor(page[-1])-anchor(page[0]))/max(1,len(page)-1)
        for j,k in enumerate(page):
            if j:
                latest=bottom-sum(heights[n] for n in page[j:])-6*(len(page)-j-1)
                top=min(latest,max(top+6,baseline+step*j-anchor(k)))
            h,w,left,staff=dims[k]
            unit=min(scale(dims[k]),(bottom-top)/h)
            x=max(27,min(start-left*unit,W-27-w*unit))
            c.drawImage(ImageReader(load(ids[k]).convert('L')),x,H-top-h*unit,w*unit,h*unit)
            top+=unit*h
        c.showPage()
    c.save()
    return buf.getvalue()
