// Shared drawing helpers for the manga-style mock-ups (manga.html, manga-cast.html, manga-motion.html).
// Shapes are plain polygons, so they can be redrawn on a Tk canvas or with Pillow.
const INK='#1d1a1e',PAPER='#f4f4f3',GREY='#6b676d',RULE='#c9c7ca';
const SPOT={nuri:'#8edcc6',sera:'#e8a0ab',yuki:'#a8cbf2',akane:'#f99a72',shizuku:'#a3b4da',hinata:'#f3dc84',sakura:'#f8aecb',reika:'#c5abf0'};
let uid=0,seed=7;const rnd=()=>(seed=(seed*16807)%2147483647)/2147483647;
const P=a=>a.map(p=>p.map(v=>v.toFixed(1)).join()).join(' ');
const poly=(a,f,s='none',w=0)=>`<polygon points="${P(a)}" fill="${f}" stroke="${s}" stroke-width="${w}" stroke-linejoin="miter"/>`;
const text=(x,y,t,o={})=>`<text x="${x}" y="${y}" font-size="${o.s||14}" fill="${o.c||INK}" text-anchor="${o.a||'start'}" class="${o.h?'h':''}" font-weight="${o.b?700:600}" ${o.x?'text-decoration="line-through"':''}>${t}</text>`;
const clip=(a,body)=>{const i='c'+uid++;return `<clipPath id="${i}"><polygon points="${P(a)}"/></clipPath><g clip-path="url(#${i})">${body}</g>`};
const img=(id,mood,x,y,k)=>`<image href="../../assets/characters/${id}/${mood}.png" x="${x}" y="${y}" width="${405*k}" height="${344*k}"/>`;
// Face placed so the point between the eyes (205,188 in every frame) lands on cx,cy.
const face=(id,mood,cx,cy,k)=>img(id,mood,cx-205*k,cy-188*k,k);
// Halftone that fades along the y axis.
function tone(x,y,w,h,c,up=false,step=7){let s='';for(let r=0;r*step<h;r++){const t=r*step/h,q=(up?t:1-t)*step*.62;if(q<.5)continue;for(let i=0;i*step<w+step;i++)s+=`<circle cx="${x+i*step+(r%2)*step/2}" cy="${y+r*step}" r="${q.toFixed(2)}" fill="${c}"/>`}return s}
function focus(cx,cy,rx,ry,c,n=90,R=520){let s='';for(let i=0;i<n;i++){const a=i/n*6.283+rnd()*.05,w=.006+rnd()*.016,k=1+rnd()*.35;s+=poly([[cx+Math.cos(a)*rx*k,cy+Math.sin(a)*ry*k],[cx+Math.cos(a-w)*R,cy+Math.sin(a-w)*R],[cx+Math.cos(a+w)*R,cy+Math.sin(a+w)*R]],c)}return s}
// Speech balloon: body and tail share one outline; the ink is heavier at the lower right, like a pen line.
function outline(w,h,n,e){const q=[];for(let i=0;i<=720;i++){const a=i/720*2*Math.PI,c=Math.cos(a),s=Math.sin(a);q.push([Math.sign(c)*Math.abs(c)**e*w/2,Math.sign(s)*Math.abs(s)**e*h/2])}
 const L=[0];for(let i=1;i<q.length;i++)L.push(L[i-1]+Math.hypot(q[i][0]-q[i-1][0],q[i][1]-q[i-1][1]));
 const out=[];for(let i=0,j=0;i<n;i++){const t=L[720]*i/n;while(L[j+1]<t)j++;out.push(q[j])}return out}
function balloon(x,y,w,h,tip,o={}){const cx=x+w/2,cy=y+h/2,kind=o.kind||'normal';let d='';
 const at=(q,k=0)=>{const L=Math.hypot(q[0]/w,q[1]/h);return[cx+q[0]+q[0]/w/L*k,cy+q[1]+q[1]/h/L*k]},j=q=>q.map(v=>v.toFixed(1)).join();
 if(kind==='angry'){const n=2*Math.round((w+h)/26),b=outline(w,h,n,.8).map((q,i)=>at(q,i%2?-9:[7,2,10,4][(i/2)%4]));
  if(tip){let m=1e9,k=0;b.forEach((q,i)=>{const v=Math.hypot(q[0]-tip[0],q[1]-tip[1]);if(i%2===0&&v<m){m=v;k=i}});b[k]=tip}d='M'+b.map(j).join('L')+'Z'}
 else if(kind==='joy'){const n=Math.round((w+h)/19),b=outline(w-10,h-10,n,.75).map(q=>at(q));
  d='M'+j(b[0])+b.map((_,i)=>{const a=b[i],c=b[(i+1)%n],m=[(a[0]+c[0])/2,(a[1]+c[1])/2],L=Math.hypot(m[0]-cx,m[1]-cy),nx=(c[1]-a[1]),ny=-(c[0]-a[0]);return`Q${j([m[0]+nx*.5,m[1]+ny*.5])} ${j(c)}`}).join('')+'Z'}
 else d='M'+outline(w,h,90,.62).map(q=>j(at(q))).join('L')+'Z';
 let t='';if(tip&&kind!=='angry'){const k=o.root||.45,bx=cx+(tip[0]-cx)*k,by=cy+(tip[1]-cy)*k,D=Math.hypot(tip[0]-cx,tip[1]-cy),nx=-(tip[1]-cy)/D*10,ny=(tip[0]-cx)/D*10,b=o.bend??8;
  const mx=(bx+tip[0])/2,my=(by+tip[1])/2+b;t=`M${j([bx+nx,by+ny])}Q${j([mx+nx*.5,my+ny*.5])} ${j(tip)}Q${j([mx-nx*.5,my-ny*.5])} ${j([bx-nx,by-ny])}Z`}
 const f=o.fill||PAPER,q=(p,a)=>p?`<path d="${p}" stroke-linejoin="round" ${a}/>`:'';
 if(kind==='whisper')return (o.halo?q(d,`fill="${PAPER}" stroke="${PAPER}" stroke-width="9"`):'')+q(d,`fill="${f}"`)+q(d,`fill="none" stroke="${INK}" stroke-width="2.5" stroke-dasharray="1 6" stroke-linecap="round"`);
 const g=(dx,dy)=>`<g transform="translate(${dx} ${dy})" fill="${INK}" stroke="${INK}" stroke-width="4">${q(d,'')+q(t,'')}</g>`;
 return (o.halo?`<g fill="${PAPER}" stroke="${PAPER}" stroke-width="10">${q(d,'')+q(t,'')}</g>`:'')+g(2,2.5)+g(1,1.2)+g(0,0)+q(d,`fill="${f}"`)+q(t,`fill="${f}"`)}
// Hand-lettered sound word
const sfx=(x,y,t,s,rot,fill=PAPER,edge=INK,w=6)=>`<text transform="translate(${x} ${y}) rotate(${rot}) skewX(-12)" class="h" font-size="${s}" fill="${fill}" stroke="${edge}" stroke-width="${w}" paint-order="stroke" stroke-linejoin="round" letter-spacing="-2">${t}</text>`;
const button=(x,y,w,h,t,main,c)=>poly([[x+6,y],[x+w,y],[x+w-6,y+h],[x,y+h]],main?c:PAPER,INK,2)+text(x+w/2,y+h/2+5,t,{a:'middle',b:1});
const check=(x,y,on)=>poly([[x,y],[x+16,y],[x+16,y+16],[x,y+16]],PAPER,INK,2)+(on?`<path d="M${x+3} ${y+8}l4 5 10-14" fill="none" stroke="${INK}" stroke-width="3"/>`:'');
const cross=(x,y,c=GREY)=>`<path d="M${x-4} ${y-4}l8 8m0-8l-8 8" stroke="${c}" stroke-width="2"/>`;
const page=(w,h)=>poly([[0,0],[w,0],[w,h],[0,h]],PAPER);
const set=(id,s)=>document.getElementById(id).innerHTML=s;
document.head.insertAdjacentHTML('beforeend',`<style>@font-face{font-family:Han;src:url(fonts/han.woff2)}
@font-face{font-family:Pre;font-weight:600;src:url(fonts/pre600.woff2)}
@font-face{font-family:Pre;font-weight:700;src:url(fonts/pre700.woff2)}
body{margin:0;padding:32px;background:#c9ced3;display:flex;flex-wrap:wrap;gap:36px;align-items:flex-start;width:1420px}
body.dark{background:#23282e}
svg{display:block;font-family:Pre,'Malgun Gothic',sans-serif;font-weight:600;font-size:14px}
.h{font-family:Han,sans-serif;font-weight:400}
section{display:flex;flex-wrap:wrap;gap:36px;align-items:flex-start;width:1420px}</style>`);
document.body.insertAdjacentHTML('afterbegin',`<svg width="0" height="0" style="position:absolute">
<filter id="cut" x="-5%" y="-5%" width="110%" height="110%"><feGaussianBlur in="SourceAlpha" stdDeviation="2.2"/><feComponentTransfer><feFuncA type="linear" slope="14" intercept="-.9"/></feComponentTransfer><feComposite operator="in" in2="SourceAlpha" result="x"/>
<feGaussianBlur in="SourceAlpha" stdDeviation="2.2"/><feComponentTransfer result="m"><feFuncA type="linear" slope="14" intercept="-.7"/></feComponentTransfer><feFlood flood-color="#f4f4f3"/><feComposite in2="m" operator="in" result="p"/><feMerge><feMergeNode in="p"/><feMergeNode in="SourceGraphic"/></feMerge></filter>
<filter id="mono" color-interpolation-filters="sRGB"><feColorMatrix type="saturate" values="0"/><feComponentTransfer><feFuncR type="table" tableValues=".11 .2 .5 .84 .955"/><feFuncG type="table" tableValues=".1 .2 .5 .84 .955"/><feFuncB type="table" tableValues=".12 .2 .5 .84 .955"/></feComponentTransfer></filter></svg>`);
