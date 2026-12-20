let books=[],filter='scores'
const picked=new Map()
let visibleBooks=[]
function bulkMessage(message=''){
 $('bulkError').hidden=!message
 $('bulkError').textContent=message
}
function syncPicked(){
 const n=picked.size,shown=visibleBooks.filter(b=>picked.has(b.id)).length
 $('pickAll').disabled=!visibleBooks.length
 $('pickAll').checked=shown>0&&shown===visibleBooks.length
 $('pickAll').indeterminate=shown>0&&shown<visibleBooks.length
 $('selection').classList.toggle('active',n>0)
 $('pickedCount').textContent=n?n+' selected'+(shown<n?' ('+(n-shown)+' hidden by filters)':''):''
 for(const id of ['clearPicked','downloadPicked','optimizePicked','deletePicked'])$(id).hidden=!n
 for(const box of $('books').querySelectorAll('.pick input'))box.checked=picked.has(box.value)
}
function pickBook(b,checked){
 if(checked)picked.set(b.id,b)
 else picked.delete(b.id)
}
$('pickAll').onchange=()=>{
 for(const b of visibleBooks)pickBook(b,$('pickAll').checked)
 bulkMessage();syncPicked()
}
$('clearPicked').onclick=()=>{picked.clear();bulkMessage();syncPicked()}
$('deletePicked').onclick=()=>askDelete([...picked.values()])
async function bulkRequest(route,selection,optimize=false){
 const files=selection.map(({id,revision})=>({id,revision}))
 const r=await fetch(route,{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({files,optimize})})
 if(!r.ok)throw Error('Unable to complete the request. Refresh the library and try again.')
 if(r.headers.get('Content-Type')==='application/zip')return r.blob()
 const result=await r.json()
 if(result.error)throw Error(result.error)
 return result
}
$('downloadPicked').onclick=()=>downloadScores(false)
$('optimizePicked').onclick=()=>downloadScores(true)
async function downloadScores(optimize){
 const button=$(optimize?'optimizePicked':'downloadPicked')
 const label=button.textContent
 button.disabled=true;button.textContent='Preparing ZIP…';bulkMessage()
 try{
  const data=await bulkRequest('archive',[...picked.values()],optimize)
  const a=document.createElement('a')
  a.href=URL.createObjectURL(data);a.download=optimize?'PianoPress - Optimized.zip':'PianoPress.zip'
  document.body.append(a);a.click();a.remove()
  setTimeout(()=>URL.revokeObjectURL(a.href),60000)
 }catch(e){bulkMessage(e.message)}
 finally{button.disabled=false;button.textContent=label}
}
function display(panel){
 for(const id of ['shelf','reader','studio','batchPanel'])$(id).hidden=id!==panel
 if(panel!=='reader')$('document').removeAttribute('src')
 $('create').textContent=panel!=='studio'&&items.length?'Continue score':'＋ New score'
 window.scrollTo(0,0)
}
function readPDF(book){
 display('reader')
 $('xmlOpen').onclick=()=>convertScore(book)
 $('xmlOpen').disabled=!book.pages
 $('sharpOpen').onclick=()=>openSharpener(book)
 $('sharpOpen').disabled=!book.pages
 $('deleteOpen').onclick=()=>askDelete(book)
 $('emailOpen').onclick=()=>openMail(book)
 $('reading').textContent=book.title
 const link=$('youtube')
 link.hidden=!book.source
 link.removeAttribute('href')
 link.onclick=null
 if(book.source){
  link.href=book.source
  link.onclick=async event=>{
   event.preventDefault()
   try{
    const response=await fetch('youtube/'+book.id,{method:'POST'})
    if(!response.ok)throw Error()
   }catch{prompt('Copy this link to open the video in your browser.',book.source)}
  }
 }
 const path=book.id+'/'+encodeURIComponent(book.title+'.pdf')
 $('document').src='read/'+path+'#view=FitH'
 $('copy').href='copy/'+path
 $('copy').download=book.title+'.pdf'
}
const xmlJobs=new Map()
async function convertScore(book){
 const dialog=$('xmlDialog'),status=$('xmlStatus'),download=$('xmlDownload'),launch=$('xmlLaunch')
 const key=book.id+':'+book.revision
 dialog.dataset.key=key
 $('xmlTitle').textContent=book.title
 $('xmlClose').onclick=()=>dialog.close()
 download.hidden=launch.hidden=true
 $('xmlProgress').hidden=false
 status.textContent='Audiveris is reading the score locally. This may take several minutes. You can close this dialog and return to this button while PianoPress stays open.'
 dialog.showModal()
 try{
  if(!xmlJobs.has(key))xmlJobs.set(key,action('musicxml',{id:book.id,revision:book.revision}))
  const result=await xmlJobs.get(key)
  if(dialog.dataset.key!==key)return
  status.textContent='Editable draft saved in PianoPress / MusicXML as '+result.name
  download.href='musicxml/'+result.token
  download.download=result.name
  download.hidden=launch.hidden=false
  launch.onclick=async()=>{
   launch.disabled=true
   try{await action('musescore',{token:result.token});dialog.close()}
   catch(e){status.textContent=e.message;xmlJobs.delete(key)}
   finally{launch.disabled=false}
  }
 }catch(e){
  xmlJobs.delete(key)
  if(dialog.dataset.key===key)status.textContent=e.message
 }finally{if(dialog.dataset.key===key)$('xmlProgress').hidden=true}
}
function askDelete(book){
 const dialog=$('deleteDialog'),confirm=$('confirmDelete'),cancel=$('cancelDelete')
 const selection=Array.isArray(book)?book:[book]
 if(!selection.length)return
 $('deleteHeading').textContent=selection.length===1?'Delete this PDF?':'Delete '+selection.length+' PDFs?'
 $('deleteName').textContent=selection.map(b=>b.title+'.pdf').join('\n')
 $('deleteName').scrollTop=0
 $('deleteError').textContent=''
 cancel.onclick=()=>dialog.close()
 dialog.oncancel=e=>{if(confirm.disabled)e.preventDefault()}
 confirm.onclick=async()=>{
  if(confirm.disabled)return
  confirm.disabled=cancel.disabled=true
  try{
   const result=await bulkRequest('recycle-many',selection)
   if(!result.removed)throw Error('Your system could not move the selected files. Close any apps using them and retry.')
   dialog.close()
   bulkMessage(result.failed.length?'Could not move '+result.failed.join(', ')+'. Close any apps using these files and retry.':'')
   await showLibrary()
  }catch(e){$('deleteError').textContent=e.message}
  finally{confirm.disabled=cancel.disabled=false}
 }
 dialog.showModal()
 cancel.focus()
}
function drawLibrary(){
 const query=$('search').value.trim().toLocaleLowerCase()
 const seen=new Set()
 const matches=books.filter(b=>{
  const variant=/ - Sharpened \d+(?: \(\d+\))?$/.test(b.title)
  const earlier=Boolean(!variant&&b.source&&seen.has(b.source))
  if(b.source&&!earlier&&!variant)seen.add(b.source)
  return (filter==='all'||earlier===(filter==='previous'))&&b.title.toLocaleLowerCase().includes(query)
 })
 for(const el of document.querySelectorAll('[data-filter]'))el.setAttribute('aria-pressed',el.dataset.filter===filter)
 if($('sort').value==='name')matches.sort((a,b)=>a.title.localeCompare(b.title))
 if($('sort').value==='pages')matches.sort((a,b)=>b.pages-a.pages)
 visibleBooks=matches
 $('books').replaceChildren()
 $('total').textContent=matches.length+' PDF'+(matches.length===1?'':'s')
 $('empty').textContent=matches.length?'':query?'No matches. Try another title.':'No scores here yet. Choose New score or open the scores folder to add a PDF.'
 for(const b of matches){
  const button=document.createElement('button')
  button.className='book'
  button.innerHTML='<span class="paper"><img loading="lazy" alt=""></span><strong></strong><span class="bar"><small></small><small></small></span>'
  const image=button.querySelector('img')
  if(b.pages)image.src='cover/'+b.id
  else image.alt='PDF'
  button.querySelector('strong').textContent=b.title
  button.title=b.title
  const labels=button.querySelectorAll('small')
  labels[0].textContent=b.pages?b.pages+' page'+(b.pages===1?'':'s'):'PDF'
  labels[1].textContent=new Date(b.modified).toLocaleDateString(undefined,{month:'short',day:'numeric',year:'numeric'})
  button.onclick=()=>readPDF(b)
  const card=document.createElement('div'),remove=document.createElement('button')
  card.className='scoreCard'
  remove.className='remove'
  remove.textContent='Delete'
  remove.setAttribute('aria-label','Delete '+b.title+'.pdf')
  remove.onclick=()=>askDelete(b)
  const pick=document.createElement('label'),box=document.createElement('input')
  pick.className='pick'
  box.type='checkbox';box.value=b.id
  box.setAttribute('aria-label','Select '+b.title+'.pdf')
  box.onchange=()=>{pickBook(b,box.checked);bulkMessage();syncPicked()}
  pick.append(box)
  card.append(button,pick,remove)
  $('books').append(card)
 }
 syncPicked()
}
async function showLibrary(saved){
 display('shelf')
 try{
  if(!books.length)$('empty').textContent='Loading scores…'
  books=await (await fetch('library')).json()
  const live=new Map(books.map(b=>[b.id,b.revision]))
  for(const [id,b] of picked)if(live.get(id)!==b.revision)picked.delete(id)
  if(saved){filter='scores';$('search').value='';$('sort').value='recent'}
  drawLibrary()
  const found=books.find(b=>b.title===saved)
  if(found)readPDF(found)
 }catch(e){$('empty').textContent='Could not load the library. Restart PianoPress and try again.'}
}
$('home').onclick=$('back').onclick=$('refresh').onclick=()=>showLibrary()
$('create').onclick=()=>display('studio')
$('folder').onclick=()=>fetch('folder',{method:'POST'})
$('search').oninput=$('sort').onchange=drawLibrary
for(const el of document.querySelectorAll('[data-filter]'))el.onclick=()=>{filter=el.dataset.filter;drawLibrary()}
document.addEventListener('keydown',e=>{
 if(document.querySelector('dialog[open]'))return
 if(e.key==='Escape'&&!$('reader').hidden)showLibrary()
 if((e.ctrlKey||e.metaKey)&&e.key==='f'&&!$('shelf').hidden){e.preventDefault();$('search').focus()}
})
function openSharpener(book){
 const dialog=$('sharpDialog'),page=$('sharpPage'),amount=$('sharpAmount'),save=$('sharpSave')
 const cancel=$('sharpCancel'),view=$('sharpView'),status=$('sharpStatus'),map=$('sharpMap')
 let generation=0,timer,before,after,x=.19,y=.5,busy=false
 page.replaceChildren()
 for(let i=0;i<book.pages;i++)page.append(new Option(i+1,i))
 amount.value=65
 function paint(){
  const w=before.width,h=before.height,cw=Math.min(340,w),ch=Math.min(190,h)
  const left=Math.max(0,Math.min(w-cw,Math.round(x*w-cw/2)))
  const top=Math.max(0,Math.min(h-ch,Math.round(y*h-ch/2)))
  map.width=w;map.height=h
  const ctx=map.getContext('2d')
  ctx.drawImage(before,0,0)
  ctx.strokeStyle='#008364';ctx.lineWidth=Math.max(3,w/320)
  ctx.strokeRect(left,top,cw,ch)
  for(const [canvas,image] of [[$('sharpBefore'),before],[$('sharpAfter'),after]]){
   canvas.width=cw;canvas.height=ch
   canvas.getContext('2d').drawImage(image,left,top,cw,ch,0,0,cw,ch)
  }
 }
 map.onclick=e=>{
  const rect=map.getBoundingClientRect()
  x=(e.clientX-rect.left)/rect.width;y=(e.clientY-rect.top)/rect.height
  if(before&&after)paint()
 }
 async function request(route,strength){
  const res=await fetch(route,{method:'POST',headers:{'Content-Type':'application/json'},
   body:JSON.stringify({id:book.id,revision:book.revision,page:Number(page.value),strength})})
  if(!res.ok)throw Error('Could not open this PDF. Refresh your library and try again.')
  if(res.headers.get('Content-Type')==='image/png')return createImageBitmap(await res.blob())
  const data=await res.json()
  if(data.error)throw Error(data.error)
  return data
 }
 function update(){
  const token=++generation
  clearTimeout(timer)
  $('sharpValue').textContent=amount.value+'%'
  save.disabled=true
  status.textContent='Preparing preview…'
  timer=setTimeout(async()=>{
   try{
    const pair=await Promise.all([request('sharp-preview',0),request('sharp-preview',Number(amount.value))])
    if(token!==generation){pair.forEach(im=>im.close());return}
    before?.close();after?.close()
    ;[before,after]=pair
    paint();view.hidden=false;save.disabled=false
    status.textContent='Applies to all pages. The original PDF stays in your library.'
   }catch(e){if(token===generation){status.textContent=e.message;view.hidden=true}}
  },180)
 }
 page.onchange=()=>{view.hidden=true;update()}
 amount.oninput=update
 cancel.onclick=()=>dialog.close()
 dialog.oncancel=e=>{if(busy)e.preventDefault()}
 dialog.onclose=()=>{generation++;clearTimeout(timer);before?.close();after?.close()}
 save.onclick=async()=>{
  busy=save.disabled=cancel.disabled=page.disabled=amount.disabled=true
  status.textContent='Sharpening all pages…'
  try{
   const result=await request('sharpen',Number(amount.value))
   dialog.close()
   await showLibrary(result.saved)
  }catch(e){status.textContent=e.message}
  finally{busy=save.disabled=cancel.disabled=page.disabled=amount.disabled=false}
 }
 view.hidden=true
 dialog.showModal()
 update()
}
showLibrary()
