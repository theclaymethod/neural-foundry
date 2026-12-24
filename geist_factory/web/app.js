import './components.js'
const $=id=>document.getElementById(id)
const editor=$('editor')
const recipes=[
 ['hex','Hex swatches','#RGB'],
 ['shortcuts','Shortcuts','[K]'],
 ['sparkline','Sparkline','[2,5,8]'],
 ['spoilers','Spoilers','||…||'],
 ['redline','Word rules','redline'],
 ['neural_slop','Neural slop','64 states']
]
function checkbox(label,on,change,hint=''){
 const row=document.createElement('label')
 row.innerHTML='<ui-checkbox '+(on?'default-checked':'')+'><ui-checkbox-indicator>✓</ui-checkbox-indicator></ui-checkbox>'+label+(hint?'<small>'+hint+'</small>':'')
 row.firstChild.addEventListener('checkedchange',()=>queueMicrotask(change))
 return row
}
for(const [key,label,hint] of recipes){
 const row=checkbox(label,true,compile,hint)
 row.className='check'
 row.firstChild.id=key
 $('recipes').append(row)
}
let generation=0, timer, build, urls={}, face, settings, useLine=false
const palettes=document.createElement('style')
document.head.append(palettes)
function restyle(){
 const palette=$('palette').value
 $('accent').hidden=palette!=='custom'
 editor.classList.toggle('dark',palette==='dark')
 if(!build)return
 const changes=Object.entries(build.palette).filter(([key])=>key.endsWith('.mark')||key.endsWith('.chart')).map(([,i])=>i+' '+$('accent').value)
 const custom='@font-palette-values --geist-mega-custom {font-family: "Geist Mega"; base-palette: 0;'+(changes.length?'override-colors: '+changes.join(',')+';':'')+'}'
 palettes.textContent=build.css.slice(build.css.indexOf('\n'))+custom
 editor.style.fontPalette='--geist-mega-'+palette
 const tag=Object.keys(build.sets)[0]
 editor.style.fontFeatureSettings='"calt" 1, "liga" 0'+(tag&&useLine?', "'+tag+'" 1':'')
 settings=build.css+custom+'\n.geist-mega { font-palette: '+editor.style.fontPalette+'; font-feature-settings: '+editor.style.fontFeatureSettings+'; }'
}
function compile(){
 const id=++generation
 clearTimeout(timer)
 $('status').textContent='Compiling font…'
 $('copy').disabled=true
 for(const ext of ['woff2','ttf'])$(ext).removeAttribute('href')
 timer=setTimeout(async()=>{
  try{
   const base=$('base').value
   const mix=recipes.map(([key])=>key).filter(key=>$(key).checked)
   const words=$('words').value.split(',').map(x=>x.trim()).filter(Boolean)
   const response=await fetch('/compile',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({base,mix,words,style:$('style').value})})
   const next=await response.json()
   if(!response.ok)throw Error(next.error)
   const bytes=ext=>Uint8Array.from(atob(next.fonts[ext]),c=>c.charCodeAt(0))
   const loaded=await new FontFace('Geist Mega',bytes('woff2')).load()
   if(id!==generation)return
   if(face)document.fonts.delete(face)
   document.fonts.add(loaded)
   face=loaded
   build=next
   editor.style.fontFamily='"Geist Mega"'
   editor.style.fontSize=base==='mono'?'clamp(16px, 2.28vw, 37px)':''
   for(const ext of ['woff2','ttf']){
    if(urls[ext])URL.revokeObjectURL(urls[ext])
    urls[ext]=URL.createObjectURL(new Blob([bytes(ext)],{type:'font/'+ext}))
    $(ext).href=urls[ext]
   }
   $('sets').replaceChildren()
   for(const tag of Object.keys(build.sets)){
    const row=checkbox('Line chart ('+tag+')',useLine,()=>{useLine=row.firstChild.checked;restyle()})
    $('sets').append(row)
   }
   restyle()
   $('status').textContent=(build.woff2/1024).toFixed(1)+' KiB WOFF2 · '+build.lookups+' lookups'
   $('copy').disabled=false
  }catch(e){if(id===generation)$('status').textContent=e.message}
 },180)
}
$('copy').onclick=async()=>{
 try{await navigator.clipboard.writeText(settings);$('copy').textContent='Copied'}
 catch{$('copy').textContent='Clipboard unavailable'}
 setTimeout(()=>$('copy').textContent='Copy CSS',1800)
}
$('base').onchange=$('style').onchange=$('words').oninput=compile
$('palette').onchange=$('accent').oninput=restyle
compile()
