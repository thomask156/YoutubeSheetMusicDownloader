"""Local Audiveris MusicXML conversion, isolated per export."""
import os,subprocess,tempfile,shutil,zipfile,threading,sys
from pathlib import Path
from xml.etree import ElementTree as ET
from PIL import Image,ImageOps
ROOT=Path(__file__).resolve().parent
busy=threading.Lock()
import library
EXPORTS=library.ROOT/'MusicXML'

def add_title_credit(root,title):
    # MusicXML page coordinates use tenths of a staff space from bottom left.
    layout='defaults/page-layout/'
    width=float(root.findtext(layout+'page-width','1200'))
    height=float(root.findtext(layout+'page-height','1600'))
    top=float(root.findtext(layout+'page-margins/top-margin','80'))
    size=min(22,max(10,round(850/max(1,len(title)))))
    heading=ET.Element('credit',page='1')
    ET.SubElement(heading,'credit-type').text='title'
    ET.SubElement(heading,'credit-words',{
        'default-x':f'{width/2:g}','default-y':f'{height-top:g}',
        'font-size':str(size),'justify':'center','halign':'center','valign':'top'
    }).text=title
    root.insert(list(root).index(root.find('part-list')),heading)

def convert(payload):
    import library,pypdfium2 as pdf
    if not busy.acquire(False):raise ValueError('Another score is being converted. Wait for it to finish.')
    try:
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as scratch:
            folder=Path(scratch)
            with library.guard:
                path,expected=next(iter(library.selected([payload]).values()))
                with pdf.PdfDocument(path) as doc:
                    title=doc.get_metadata_value('Title').strip()
                    if not title or title.lower()=='untitled':title=path.stem
                    for i,page in enumerate(doc):
                        scale=min(300/72,4200/max(page.get_size()))
                        bitmap=page.render(scale=scale,grayscale=True)
                        bitmap.to_pil().save(folder/f'{i}.png')
                        bitmap.close()
                        page.close()
                    count=len(doc)
            xml=recognize(folder,list(range(count)),title,whole_pages=True)
            with library.guard:
                library.selected([payload])
                EXPORTS.mkdir(exist_ok=True)
                for i in range(1,10000):
                    target=EXPORTS/(path.stem+('' if i==1 else f' ({i})')+'.musicxml')
                    try:
                        with target.open('xb') as f:f.write(xml)
                    except FileExistsError:continue
                    return target
                raise ValueError('Too many copies of this score.')
    except subprocess.TimeoutExpired:
        raise ValueError('Recognition timed out. Try a shorter PDF.')
    finally:busy.release()

def recognize(folder,ids,title,credit='',arranger='',notice='',out=None,whole_pages=False):
    engine=os.environ.get('PIANOPRESS_AUDIVERIS') or shutil.which('audiveris')
    if not engine and sys.platform=='darwin':
        engine='/Applications/Audiveris.app/Contents/MacOS/Audiveris'
    if not engine or not Path(engine).is_file():
        raise ValueError('Install Audiveris and set PIANOPRESS_AUDIVERIS to its executable. PDF creation works without it.')
    with tempfile.TemporaryDirectory(dir=folder,ignore_cleanup_errors=True) as scratch:
        temp=Path(scratch).resolve()
        out=Path(out).resolve() if out else temp/'result'
        out.mkdir(exist_ok=True)
        env=os.environ.copy()
        source=temp/'score.tif'
        def pages():
            if whole_pages:
                for idx in ids:
                    with Image.open(folder/f'{idx}.png') as im:
                        yield im.convert('L')
                return
            for n in range(0,len(ids),4):
                rows=[]
                for idx in ids[n:n+4]:
                    with Image.open(folder/f'{int(idx)}.png') as im:
                        g=im.convert('L')
                        if g.width>2560 or g.width<1600:
                            g=g.resize((2160,round(g.height*2160/g.width)),Image.Resampling.LANCZOS)
                        rows.append(g)
                w=max(g.width for g in rows)
                step=max(g.height for g in rows)+100
                page=Image.new('L',(w+240,step*len(rows)+120),255)
                for k,g in enumerate(rows):
                    page.paste(g,((page.width-g.width)//2,60+k*step+(step-g.height)//2))
                yield page
        seq=pages()
        next(seq).save(source,save_all=True,append_images=seq,compression='tiff_lzw',dpi=(300,300))
        with (out/'engine.log').open('wb') as log:
            result=subprocess.run([str(engine),'-batch','-export','-output',str(out),'--',str(source)],
                           env=env,stdout=log,stderr=subprocess.STDOUT,creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0),
                           timeout=max(300,len(ids)*(180 if whole_pages else 65)))
        files=sorted(out.glob('*.mxl'))
        if result.returncode:
            raise ValueError('Audiveris could not finish reading every page. Try a clearer or shorter score.')
        if len(files)!=1:
            raise ValueError('Audiveris could not identify one continuous score. Try a clearer PDF or a shorter passage.')
        with zipfile.ZipFile(files[0]) as z:
            root=ET.fromstring(z.read(next(n for n in z.namelist() if n.lower().endswith(('.xml','.musicxml')) and not n.startswith('META-INF/'))))
        if not root.findall('.//note'): raise ValueError('No notes recognized. Try a higher resolution source.')
        for tag in ['work','movement-title','movement-number','identification','credit']:
            for elem in root.findall(tag): root.remove(elem)
        work=ET.Element('work')
        ET.SubElement(work,'work-title').text=title
        root.insert(0,work)
        info=ET.Element('identification')
        for kind,name in [('composer',credit),('arranger',arranger)]:
            if name: ET.SubElement(info,'creator',type=kind).text=name
        if notice: ET.SubElement(info,'rights').text=notice
        root.insert(1,info)
        add_title_credit(root,title)
        return ET.tostring(root,encoding='utf-8',xml_declaration=True)
