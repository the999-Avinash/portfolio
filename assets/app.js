
document.querySelectorAll('[data-filter]').forEach(b=>b.addEventListener('click',()=>{document.querySelectorAll('[data-filter]').forEach(x=>x.setAttribute('aria-pressed',String(x===b)));document.querySelectorAll('[data-category]').forEach(x=>x.hidden=b.dataset.filter!=='all'&&x.dataset.category!==b.dataset.filter)}));
const canvas=document.getElementById('ocean'),ctx=canvas.getContext('2d'),motion=matchMedia('(prefers-reduced-motion: reduce)');let w,h,raf;function resize(){const d=Math.min(devicePixelRatio||1,2);w=innerWidth;h=innerHeight;canvas.width=w*d;canvas.height=h*d;ctx.setTransform(d,0,0,d,0,0);if(motion.matches||document.body.classList.contains('ocean-paused'))draw(0)}function draw(t){ctx.clearRect(0,0,w,h);const g=ctx.createLinearGradient(0,0,w,h);g.addColorStop(0,'#04131f');g.addColorStop(.5,'#082d40');g.addColorStop(1,'#03101b');ctx.fillStyle=g;ctx.fillRect(0,0,w,h);for(let j=0;j<9;j++){ctx.beginPath();for(let x=0;x<=w+10;x+=10){let y=h*.55+j*25+Math.sin(x*.004+j*.45+t*.0005)*55+Math.cos(x*.009-t*.0003)*18;x===0?ctx.moveTo(x,y):ctx.lineTo(x,y)}ctx.strokeStyle='rgba(86,244,219,'+(0.035+j*.005)+')';ctx.stroke()}for(let i=0;i<45;i++){let x=(i*173.7)%w,y=((i*97.3-t*.008)%h+h)%h;ctx.fillStyle='rgba(135,232,236,.22)';ctx.fillRect(x,y,1.5,1.5)}if(!document.hidden&&!motion.matches&&!document.body.classList.contains('ocean-paused'))raf=requestAnimationFrame(draw)}resize();if(!motion.matches)raf=requestAnimationFrame(draw);addEventListener('resize',resize);

document.querySelectorAll('[data-contact]').forEach(btn=>btn.addEventListener('click',()=>{const open=btn.getAttribute('aria-expanded')!=='true';document.querySelectorAll('[data-contact]').forEach(b=>{b.setAttribute('aria-expanded','false');document.getElementById(b.getAttribute('aria-controls')).hidden=true});if(open){btn.setAttribute('aria-expanded','true');document.getElementById(btn.getAttribute('aria-controls')).hidden=false;}}));
document.querySelectorAll('[data-copy]').forEach(btn=>btn.addEventListener('click',async()=>{const status=btn.nextElementSibling;try{await navigator.clipboard.writeText(btn.dataset.copy);status.textContent='Copied';}catch{status.textContent='Select and copy the detail above.';}}));
const scene=document.querySelector('.hero-scene');if(scene&&matchMedia('(pointer:fine)').matches){scene.addEventListener('pointermove',e=>{if(motion.matches||document.body.classList.contains('ocean-paused'))return;const b=scene.getBoundingClientRect();scene.querySelector('.orb').style.transform='rotateX('+((.5-(e.clientY-b.top)/b.height)*28)+'deg) rotateY('+(((e.clientX-b.left)/b.width-.5)*36)+'deg) translateZ(25px)';});scene.addEventListener('pointerleave',()=>scene.querySelector('.orb').style.removeProperty('transform'));}

const oceanToggle=document.getElementById('ocean-toggle');
let paused=motion.matches;
function applyOceanState(){
 document.body.classList.toggle('ocean-paused',paused);
 document.body.classList.toggle('ocean-active',!paused&&!motion.matches);
 oceanToggle.setAttribute('aria-pressed',String(paused));
 oceanToggle.textContent=paused?'Ocean effects: off':'Ocean effects: on';
}
function syncOcean(){applyOceanState();cancelAnimationFrame(raf);if(paused||motion.matches){draw(0);document.querySelectorAll('.bubble-burst').forEach(b=>b.remove());scene?.querySelector('.orb')?.style.removeProperty('transform');}else if(!document.hidden)raf=requestAnimationFrame(draw);}
oceanToggle.addEventListener('click',()=>{if(motion.matches)return;paused=!paused;syncOcean();});
motion.addEventListener('change',()=>{paused=motion.matches;oceanToggle.disabled=motion.matches;syncOcean();});
oceanToggle.disabled=motion.matches;
applyOceanState();
document.addEventListener('click',e=>{
 if(paused||motion.matches)return;
 const target=e.target instanceof Element?e.target:document.body;
 const b=target.getBoundingClientRect();
 const x=e.detail===0?b.left+b.width/2:e.clientX,y=e.detail===0?b.top+b.height/2:e.clientY;
 while(document.querySelectorAll('.bubble-burst').length>63)document.querySelector('.bubble-burst').remove();
 for(let i=0;i<9;i++){
  const bubble=document.createElement('span');bubble.className='bubble-burst';bubble.setAttribute('aria-hidden','true');
  bubble.style.setProperty('--x',(x+(Math.random()-.5)*42)+'px');bubble.style.setProperty('--y',y+'px');
  bubble.style.setProperty('--diameter',(6+Math.random()*17)+'px');bubble.style.setProperty('--dx',((Math.random()-.5)*100)+'px');
  document.body.append(bubble);bubble.addEventListener('animationend',()=>bubble.remove(),{once:true});setTimeout(()=>bubble.remove(),1500);
 }
});

 document.addEventListener('visibilitychange',()=>{cancelAnimationFrame(raf);if(!document.hidden&&!paused&&!motion.matches)raf=requestAnimationFrame(draw);});
 oceanToggle.addEventListener('click',()=>{if(paused)scene?.querySelector('.orb')?.style.removeProperty('transform');});

document.addEventListener('keydown',e=>{if(e.key==='Escape'){const open=document.querySelector('[data-contact][aria-expanded=true]');if(open){open.setAttribute('aria-expanded','false');document.getElementById(open.getAttribute('aria-controls')).hidden=true;open.focus();}}});
