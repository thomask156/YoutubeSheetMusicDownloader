async function action(route,params={}){
 const r=await fetch(route,{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(params)})
 if(!r.ok)throw Error(r.status===409?'Finish the current scan first.':'Request failed. Try restarting PianoPress.')
 if(route==='draft'&&r.headers.get('Content-Type').startsWith('message/'))return r.blob()
 const result=await r.json()
 if(result.error)throw Error(result.error)
 return result
}
let queueTimer,lastRows=''
function queueButton(parent,caption,run){
 const button=document.createElement('button')
 button.textContent=caption
 button.onclick=async()=>{
  try{await run()}catch(e){$('batchError').textContent=e.message}
 }
 parent.append(button)
}
function queueRows(rows){
 const signature=JSON.stringify(rows)
 if(lastRows===signature)return
 lastRows=signature
 $('queueRows').replaceChildren()
 for(const row of rows){
  const line=document.createElement('div'),title=document.createElement('div'),info=document.createElement('small')
  line.className='bar';title.className='wide';title.textContent=row.title
  info.textContent=row.detail||'';title.append(info)
  const status=document.createElement('strong')
  status.textContent=row.status;line.append(title,status)
  if(row.status==='Review'){
   queueButton(line,'Check score',async()=>{
    if(busy)throw Error('Finish the current scan first.')
    if(items.length&&!confirm('Switch scores? Any unsaved edits to the current selection will be lost.'))return
    await action('review',{index:row.index})
    display('studio')
    $('url').value=row.url
    await scan()
   })
   queueButton(line,'Dismiss',async()=>{await action('dismiss',{index:row.index});await pollQueue()})
  }
  if(row.saved)queueButton(line,'Open PDF',()=>showLibrary(row.saved))
  $('queueRows').append(line)
 }
}
async function pollQueue(){
 clearTimeout(queueTimer)
 try{
  const q=await (await fetch('queue')).json()
  const count=status=>q.rows.filter(x=>x.status===status).length
  const remaining=count('Queued')+count('Scanning')
  $('batchButton').textContent=q.running?'Playlists · '+remaining+' left':count('Review')?'Playlists · '+count('Review')+' to review':'Playlists'
  $('batchStatus').textContent=q.message
  const totals=[[count('Saved'),'saved'],[count('Already listed')+count('Duplicate'),'duplicates skipped'],[count('Review'),'to review'],[count('Preview only'),'excerpts'],[count('No score detected'),'without a score'],[count('Unavailable'),'unavailable'],[count('Failed'),'failed']]
  $('batchCounts').textContent=totals.filter(([n])=>n).map(([n,text])=>n+' '+text).join(' · ')
  $('startBatch').hidden=q.running
  $('stopBatch').hidden=!q.running
  for(const id of ['links','batchRate','batchQuality'])$(id).disabled=q.running
  queueRows(q.rows)
  if(q.running)queueTimer=setTimeout(pollQueue,1400)
  else if(!$('shelf').hidden&&q.rows.length)await showLibrary()
 }catch(e){$('batchError').textContent='Cannot read the queue. Reopen Playlists to retry.'}
}
$('batchButton').onclick=()=>{display('batchPanel');pollQueue()}
$('startBatch').onclick=async()=>{
 $('batchError').textContent=''
 $('startBatch').disabled=true
 try{
  await action('batch',{links:$('links').value,rate:+$('batchRate').value,region:[0,100],economy:$('batchQuality').value==='1080'})
  $('links').value=''
  $('stopBatch').disabled=false
  await pollQueue()
 }catch(e){$('batchError').textContent=e.message}
 finally{$('startBatch').disabled=false}
}
$('stopBatch').onclick=async()=>{
 try{await action('stop');$('stopBatch').disabled=true}
 catch(e){$('batchError').textContent=e.message}
}
const originalSubmit=$('form').onsubmit
$('form').onsubmit=e=>{
 const link=new URL($('url').value)
 if(link.searchParams.has('list')&&!link.searchParams.has('v')&&link.hostname!=='youtu.be'){
  e.preventDefault()
  $('links').value=link.href
  $('batchButton').click()
 }else originalSubmit(e)
}
pollQueue()

function openMail(current){
 $('mailChoices').replaceChildren()
 $('mailResult').textContent=''
 $('direct').open=false
 $('mailPassword').value=''
 const choices=current?[current,...books.filter(b=>b.id!==current.id)]:books
 for(const book of choices){
  const label=document.createElement('label'),check=document.createElement('input')
  check.type='checkbox';check.value=book.id;check.checked=current?.id===book.id
  check.dataset.revision=book.revision
  label.append(check,document.createTextNode(book.title+'.pdf'))
  $('mailChoices').append(label)
 }
 if(!choices.length)$('mailResult').textContent='Save a score before creating an email.'
 $('mailDialog').showModal()
 $('mailChoices').scrollTop=0
}
$('closeMail').onclick=()=>$('mailDialog').close()
$('mailDialog').onclose=()=>{$('mailPassword').value=''}
$('mailDialog').oncancel=e=>{if($('closeMail').disabled)e.preventDefault()}
async function compose(send){
 const result=$('mailResult')
 result.textContent=''
 if(!$('mailAddress').reportValidity())return
 const selected=Array.from($('mailChoices').querySelectorAll('input:checked'))
 if(!selected.length){result.textContent='Choose at least one PDF.';return}
 const address=$('mailAddress').value.trim()
 const params={address,books:selected.map(x=>({id:x.value,revision:x.dataset.revision}))}
 if(send){
  if(!/^[A-Za-z0-9]{16}$/.test($('mailPassword').value.replaceAll(' ',''))){result.textContent='Enter a 16-character Google app password.';return}
  if(!confirm('Send '+selected.length+' PDF attachment(s) to '+address+' now?'))return
  params.confirm=true;params.password=$('mailPassword').value
 }
 $('mailPassword').value=''
 const controls=$('mailDialog').querySelectorAll('button,input')
 controls.forEach(x=>x.disabled=true)
 try{
  result.textContent=send?'Sending…':'Preparing draft…'
  const data=await action(send?'send':'draft',params)
  if(send){result.textContent='Gmail accepted the email for '+address+'.';return}
  const a=document.createElement('a');a.href=URL.createObjectURL(data);a.download='PianoPress.eml';a.click()
  setTimeout(()=>URL.revokeObjectURL(a.href),60000)
  result.textContent='Draft prepared. Open the downloaded file in your mail app to send it.'
 }catch(e){result.textContent=e.message}
 finally{controls.forEach(x=>x.disabled=false)}
}
$('draftMail').onclick=()=>compose(false)
$('sendMail').onclick=()=>compose(true)
