async function editCrop(item,index,preview,button){
 const frame=new Image(),dialog=$('cropper'),canvas=$('cropCanvas')
 const fields=['cropLeft','cropTop','cropRight','cropBottom'].map($)
 const initial=[0,item.top,item.width,item.top+item.height]
 let box=[...(item.crop||initial)],drag=null
 frame.src='frame/'+item.id+'.png'
 button.disabled=true
 try{await frame.decode()}catch{alert('Cannot load the original frame. Scan the video again.');return}
 finally{button.disabled=false}
 if(!items.includes(item)||dialog.open)return
 const w=frame.naturalWidth,h=frame.naturalHeight
 const ctx=canvas.getContext('2d')
 canvas.width=w;canvas.height=h
 $('cropHeading').textContent='Crop system '+(index+1)
 const clamp=(n,min,max)=>Math.max(min,Math.min(max,Math.round(n)))
 function draw(){
  const [x,y,r,b]=box,scale=w/canvas.getBoundingClientRect().width
  ctx.drawImage(frame,0,0)
  ctx.fillStyle='rgba(9,25,23,.60)'
  ctx.fillRect(0,0,w,y);ctx.fillRect(0,b,w,h-b)
  ctx.fillRect(0,y,x,b-y);ctx.fillRect(r,y,w-r,b-y)
  ctx.strokeStyle='#00876d';ctx.lineWidth=2*scale
  ctx.strokeRect(x,y,r-x,b-y)
  const s=5*scale
  ctx.fillStyle='white'
  for(const a of [x,(x+r)/2,r])for(const t of [y,(b+y)/2,b]){
   if(a===(x+r)/2&&t===(y+b)/2)continue
   ctx.fillRect(a-s,t-s,s*2,s*2);ctx.strokeRect(a-s,t-s,s*2,s*2)
  }
  $('cropSize').textContent=(r-x)+' × '+(b-y)+' px'
  const values=[x,y,w-r,h-b]
  fields.forEach((el,k)=>{
   el.min=0;el.max=(k%2?h:w)-values[(k+2)%4]-24
   el.value=values[k]
  })
 }
 function point(e){
  const rect=canvas.getBoundingClientRect()
  return [(e.clientX-rect.left)*w/rect.width,(e.clientY-rect.top)*h/rect.height]
 }
 function handle(a,t){
  const [x,y,r,b]=box,margin=13*w/canvas.getBoundingClientRect().width
  const horizontal=Math.abs(a-x)<margin?'w':Math.abs(a-r)<margin?'e':''
  const vertical=Math.abs(t-y)<margin?'n':Math.abs(t-b)<margin?'s':''
  if(a<x-margin||a>r+margin||t<y-margin||t>b+margin)return ''
  return (vertical+horizontal)||'move'
 }
 canvas.onpointerdown=e=>{
  if(e.button!==0)return
  const [a,t]=point(e),edge=handle(a,t)
  if(!edge)return
  canvas.setPointerCapture(e.pointerId)
  drag={a,t,edge,original:[...box]}
 }
 canvas.onpointermove=e=>{
  const [a,t]=point(e),edge=drag?drag.edge:handle(a,t)
  canvas.style.cursor=!edge?'default':edge==='move'?'move':edge+'-resize'
  if(!drag)return
  const [x,y,r,b]=drag.original,dx=a-drag.a,dy=t-drag.t
  if(edge==='move'){
    const l=clamp(x+dx,0,w-r+x),u=clamp(y+dy,0,h-b+y)
    box=[l,u,l+r-x,u+b-y]
  }else{
    if(edge.includes('w'))box[0]=clamp(x+dx,0,r-24)
    if(edge.includes('n'))box[1]=clamp(y+dy,0,b-24)
    if(edge.includes('e'))box[2]=clamp(r+dx,x+24,w)
    if(edge.includes('s'))box[3]=clamp(b+dy,y+24,h)
  }
  draw()
 }
 canvas.onpointerup=canvas.onpointercancel=canvas.onlostpointercapture=()=>{drag=null}
 fields.forEach((el,k)=>el.onchange=()=>{
  const amount=clamp(Number(el.value),0,+el.max)
  box[k]=k===2?w-amount:k===3?h-amount:amount
  draw()
 })
 $('resetBox').onclick=()=>{box=[...initial];draw()}
 $('cancelBox').onclick=()=>dialog.close()
 $('applyBox').onclick=()=>{
  if(box.every((v,i)=>v===initial[i]))delete item.crop
  else item.crop=[...box]
  preview.src=item.crop?'frame/'+item.id+'/'+box.join(',')+'.png':item.id+'.png'
  button.textContent=item.crop?'Edit crop':'Crop'
  dialog.close()
 }
 dialog.showModal()
 draw()
}
