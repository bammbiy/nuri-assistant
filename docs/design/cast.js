// Each assistant has a kit: panel edges, pattern, sound words. Everything else stays shared.
const KIT={
 nuri:{slant:1,gap:8,motif:'dot',mood:'surprised',late:'두둥',hit:'득템!',done:'끝!',price:['선배! 41,900원까지','떨어졌어요!'],plan:['오늘은 두 개예요.','저녁 약속까지 챙길게요!']},
 sera:{slant:-1.2,gap:8,motif:'stripe',mood:'neutral',late:'후훗',hit:'찜!',done:'잘했어',dark:1,price:['41,900원 됐어, 동생.','누나가 지켜보고 있었지.'],plan:['저녁 약속, 누구랑이야?','누나한테만 말해 봐.']},
 yuki:{slant:.5,gap:9,motif:'snow',round:16,mood:'thinking',late:'살랑',hit:'짠~',done:'토닥',price:['자기, 41,900원이 됐어요.','한번 볼래요?'],plan:['주말엔 비워 뒀어요.','같이 푹 쉬어요, 자기.']},
 akane:{slant:1.2,gap:9,motif:'slash',bolt:1,mood:'angry',late:'쾅!',hit:'흥!',done:'제법!',price:['41,900원이야!','흥, 놓치면 바보라고!'],plan:['3시 회의, 늦지 마!','…걱정하는 거 아니거든.']},
 shizuku:{slant:0,gap:14,motif:'rule',thin:1,mood:'neutral',late:'흠.',hit:'지금.',done:'확인.',price:['…41,900원.','살 거면 지금.'],plan:['…회의, 3시간 뒤.','자료는 챙겼어?']},
 hinata:{slant:1.3,gap:9,motif:'star',pop:1,mood:'happy',late:'헐!',hit:'대박!',done:'최고!',price:['대박! 41,900원 떴어!','이건 완전 지금이야~'],plan:['저녁 약속 완전 좋겠다~','사진 보내 줘!']},
 sakura:{slant:.4,gap:8,motif:'petal',lace:1,mood:'sad',late:'어머나',hit:'짜잔!',done:'완벽!',price:['주인님, 무선 이어폰이','41,900원입니다.'],plan:['주인님, 회의 전에','따뜻한 차를 드세요.']},
 reika:{slant:0,gap:10,motif:'diamond',ornate:1,mood:'angry',late:'어머!',hit:'오호호!',done:'훌륭!',price:['41,900원이랍니다.','현명한 소비네요, 오호호!'],plan:['저녁 약속이라니,','우아하게 다녀오세요.']}};
const MOTIF={
 dot:(x,y,r)=>`<circle cx="${x}" cy="${y}" r="${r*.62}"/>`,
 star:(x,y,r)=>`<polygon points="${P([...Array(10)].map((_,i)=>{const a=i*.6283-1.2,q=i%2?r*.45:r*1.05;return[x+Math.cos(a)*q,y+Math.sin(a)*q]}))}"/>`,
 snow:(x,y,r)=>[0,1,2].map(i=>{const a=i*1.047,c=Math.cos(a)*r,s=Math.sin(a)*r;return`<path d="M${x-c} ${y-s}L${x+c} ${y+s}" style="stroke-width:${Math.max(1,r*.28)}"/>`}).join(''),
 petal:(x,y,r)=>[0,1,2,3,4].map(i=>`<ellipse transform="translate(${x} ${y}) rotate(${i*72+x})" cx="0" cy="${-r*.55}" rx="${r*.36}" ry="${r*.52}"/>`).join(''),
 diamond:(x,y,r)=>`<polygon points="${x},${y-r} ${x+r*.7},${y} ${x},${y+r} ${x-r*.7},${y}"/>`};
const STEP={dot:7,star:20,snow:22,petal:21,diamond:13};
// Pattern that grows downwards. Stripes, slashes and rules are lines instead of motifs.
function field(k,x,y,w,h,c){let s='';const m=k.motif;
 if(m==='stripe')for(let i=0;i<(w+h)/9;i++)s+=poly([[x+i*9,y],[x+i*9+1.2,y],[x+i*9-h+5,y+h],[x+i*9-h,y+h]],c);
 else if(m==='slash')for(let i=0;i<26;i++){const a=x+rnd()*(w+60),L=h*(.5+rnd()*.7),t=y+rnd()*h*.6,b=2+rnd()*7;s+=poly([[a,t],[a+b,t],[a-L*.5,t+L]],c)}
 else if(m==='rule')for(let i=0;i<h/7;i++)s+=`<rect x="${x}" y="${y+i*7}" width="${w}" height="${.6+i*7/h*2.2}" fill="${c}"/>`;
 else{const q=STEP[m];s=`<g fill="${c}" stroke="${m==='snow'?c:'none'}" stroke-linecap="round">`;for(let r=0;r*q<h+q;r++)for(let i=0;i*q<w+q;i++){const z=q*(.12+.42*r*q/h);if(z>.8)s+=MOTIF[m](x+i*q+(r%2)*q/2,y+r*q,z)}s+='</g>'}
 return s}
// Background of the overdue panel
function burst(k,cx,cy,w,h,c){const m=k.motif;if(m==='dot'||m==='slash')return focus(cx,cy,w*.43,h*.4,c,m==='slash'?110:150);
 if(m==='diamond'){let s='';for(let i=0;i<48;i++){const a=i/48*6.283;s+=poly([[cx+Math.cos(a)*w*.42,cy+Math.sin(a)*h*.42],[cx+Math.cos(a-.03)*500,cy+Math.sin(a-.03)*500],[cx+Math.cos(a+.03)*500,cy+Math.sin(a+.03)*500]],c)}return s}
 if(m==='rule'||m==='stripe')return field(k,cx+w*.12,cy-h/2-10,w*.5,h+20,c);
 let s=`<g fill="${c}" stroke="${m==='snow'?c:'none'}" stroke-linecap="round">`;for(let i=0;i<34;i++){const a=i*2.4,q=.5+.5*((i*7)%10)/10;const y=Math.sin(a)*h*.5*(.8+.3*q);if(Math.abs(y)>26)s+=MOTIF[m](cx+Math.cos(a)*w*.5*(.82+.2*q),cy+y,4+q*6)}return s+'</g>'}
const edge=(k,y,i,x1,x2)=>{const s=k.slant*8*(i%2?-1:1),w=x2-x1;if(k.bolt)return[[x1,y+s],[x1+w*.62,y-s*.35],[x1+w*.58,y+s*.55],[x2,y-s]];return[[x1,y+s],[x2,y-s]]};
const rounded=(p,r)=>{if(!r)return'M'+p.map(q=>q.map(v=>v.toFixed(1)).join()).join('L')+'Z';return p.map((q,i)=>{const a=p[(i+p.length-1)%p.length],b=p[(i+1)%p.length],f=(u,v)=>{const L=Math.hypot(v[0]-u[0],v[1]-u[1]);return[u[0]+(v[0]-u[0])/L*r,u[1]+(v[1]-u[1])/L*r].map(z=>z.toFixed(1)).join()};return`${i?'L':'M'}${f(q,a)}Q${q.join()} ${f(q,b)}`}).join('')+'Z'};
// One panel in the kit's own frame
function panel(k,C,p,body,o={}){const d=rounded(p,k.round),i='k'+uid++,w=k.dark?0:k.thin?(o.w>3?2.5:1.5):(o.w||2),xs=p.map(q=>q[0]),ys=p.map(q=>q[1]);let s='';
 if(k.pop&&o.w>=3)s+=`<path d="${d}" transform="translate(5 5)" fill="${C}"/>`;
 s+=`<clipPath id="${i}"><path d="${d}"/></clipPath><path d="${d}" fill="${o.fill||PAPER}"/><g clip-path="url(#${i})">${body}</g>`+(w?`<path d="${d}" fill="none" stroke="${INK}" stroke-width="${w}" stroke-linejoin="${k.round?'round':'miter'}"/>`:'');
 if(k.ornate){const a=Math.min(...xs),b=Math.max(...xs),t=Math.min(...ys),u=Math.max(...ys),c=o.fill===INK?C:INK;s+=`<rect x="${a+5}" y="${t+5}" width="${b-a-10}" height="${u-t-10}" fill="none" stroke="${c}" stroke-width="1"/>`+[[a+5,t+5],[b-5,t+5],[a+5,u-5],[b-5,u-5]].map(q=>`<g fill="${C}" stroke="${INK}" stroke-width="1.5">${MOTIF.diamond(q[0],q[1],7)}</g>`).join('')}
 if(k.lace&&o.lace){let l='';for(let x=20;x<Math.max(...xs)-4;x+=16){const yy=p[3][1]+(p[2][1]-p[3][1])*(x-p[3][0])/(p[2][0]-p[3][0]);l+=`<path d="M${x-8} ${yy}a8 9 0 0 0 16 0" fill="${PAPER}" stroke="${INK}" stroke-width="2"/><circle cx="${x}" cy="${yy+3.5}" r="1.8" fill="${C}" stroke="${INK}"/>`}s+=l}
 if(k.pop&&o.w>=3)s+=`<g fill="${C}" stroke="${INK}" stroke-width="2" stroke-linejoin="round">${MOTIF.star(p[0][0]+6,p[0][1]+6,11)}</g>`;
 return s}
const between=(k,y1,i1,y2,i2,x1=10,x2=430)=>[...edge(k,y1+k.gap/2,i1,x1,x2),...edge(k,y2-k.gap/2,i2,x1,x2).reverse()];
const pageOf=(k,w,h)=>poly([[0,0],[w,0],[w,h],[0,h]],k.dark?INK:PAPER);
const input=(x,y,w,t)=>poly([[x,y],[x+w,y],[x+w,y+32],[x,y+32]],PAPER,INK,2)+text(x+10,y+21,t,{c:GREY});
const fitSfx=(x,y,t,s,rot,C,edge,w)=>sfx(x,y,t,t.length>3?s*.72:t.length>2?s*.86:s,rot,C,edge,w);

/* To-do: the face reacts to the overdue item. m = optional motion hooks */
function todoWin(id,m={}){const k=KIT[id],C=SPOT[id],g=m.g||((i,s)=>s),flat=p=>p.map(q=>[...q]);
 const top=between(k,6,0,128,1);top[0][1]=top[1][1]=10;if(k.bolt){const e=edge(k,124,1,10,430).reverse();top.length=0;top.push([10,10],[430,10],...e)}
 const lateFill=k.dark?C:INK,lt=k.dark?INK:PAPER,lc=k.dark?INK:C,s7=k.slant*6;
 const row=(y,t,d,on)=>check(24,y-13,on)+text(50,y,t,{s:15,b:1,c:on===1?GREY:INK})+(on?`<path d="M50 ${y-5}h${(on)*t.length*11.4}" stroke="${INK}" stroke-width="2.5"/>`:'')+text(386,y,d,{a:'end',s:13,c:GREY})+cross(408,y-5);
 const cT=between({...k,bolt:0},384,1,524,0),yy=x=>cT[0][1]+(cT[1][1]-cT[0][1])*(x-10)/420,a=[cT[0],[262+s7,yy(262+s7)],[262-s7,520],[10,520]],b=[[270+s7,yy(270+s7)],[430,cT[1][1]],[430,520],[270-s7,520]];
 return pageOf(k,440,530)
 +g(1,panel(k,C,between(k,128,1,228,0),burst(k,215,178,420,100,k.dark?PAPER:k.motif==='dot'||k.motif==='slash'?PAPER:C)+(k.motif==='dot'||k.motif==='slash'||k.dark?'':poly([[50,150],[300,150],[300,208],[50,208]],INK))+check(26,168,0)+text(54,174,'2일 지남',{c:lc,s:14,b:1})+text(54,199,'세금계산서 발행 확인',{c:lt,s:20,h:1})+cross(408,180,lt),{fill:lateFill,w:3})
  +(m.sfx===0?'':(m.sfxg||(x=>x))(fitSfx(k.late.length>2?300:312,204,k.late,40,-9,k.dark?PAPER:C,INK,8))))
 +g(2,panel(k,C,[...edge(k,228+k.gap/2,0,10,430),...edge({...k,bolt:0},384-k.gap/2,1,10,430).reverse()],text(24,266,'오늘',{s:22,h:1})+row(294,'회의 자료 마지막 점검','오후 2시',m.tick||0)+row(326,'회의 참석','오후 3시')+row(358,'장보기',''),{w:3}))
 +g(0,panel(k,C,top,field(k,190,10,240,122,k.motif==='stripe'?INK:C)+poly(k.motif==='stripe'?[[10,10],[290,10],[206,132],[10,132]]:[[10,10],[190,10],[190,60],[10,60]],PAPER)+face(id,m.mood||k.mood,346,74,.72)+text(24,50,'할 일',{s:32,h:1})+text(98,50,(m.tick===1?4:5)+'개 남음',{s:13,c:GREY,b:1})+input(24,72,162,'할 일과 마감')+button(192,72,62,32,'추가',1,C),{w:3,lace:1}))
 +g(3,panel(k,C,a,text(24,424,'다음',{s:22,h:1})+check(24,442,0)+text(50,455,'주간 보고 정리',{s:15,b:1})+text(50,475,'금요일까지',{s:13,c:GREY})+cross(232,450)))
 +g(4,panel(k,C,b,text(284,422,'끝낸 일',{s:22,h:1})+check(284,433,1)+text(310,446,'치과에 전화',{c:GREY,x:1})+check(284,460,1)+text(310,473,'택배 보내기',{c:GREY,x:1})))
 +(m.stamp===0?'':(m.stampg||(x=>x))(fitSfx(k.done.length>2?352:364,517,k.done,26,-10,C,INK,5)))}

/* Schedule: week strip on top, the assistant comments on the plan at the bottom */
function planWin(id){const k=KIT[id],C=SPOT[id],top=between(k,6,0,118,1);top[0]=[10,10];top[1]=[430,10];if(k.bolt)top.splice(2,4,...edge(k,114,1,10,430).reverse()),top.splice(2,0);
 const day=(y1,i,y2,n,w,rows,on)=>{const p=between(k,y1,i,y2,i+1),f=on?(k.dark?C:INK):PAPER,t=on&&!k.dark?PAPER:INK,c=k.slant*4;
  return panel(k,C,p,poly([[10,y1-20],[82+c,y1-20],[82-c,y2+20],[10,y2+20]],f)+(on?'':poly([[82+c,y1-20],[84+c,y1-20],[84-c,y2+20],[82-c,y2+20]],INK))+text(45,y1+(on?58:43),n,{a:'middle',s:36,h:1,c:t})+text(45,y1+(on?78:60),w,{a:'middle',s:13,b:1,c:on&&!k.dark?C:GREY})
   +rows.map((r,j)=>{const y=y1+30+j*44;return text(98,y,r[0],{s:13,c:GREY,b:1})+text(98,y+20,r[1],{s:16,b:1})+(r[2]?poly([[322,y-4],[392,y-4],[388,y+18],[318,y+18]],r[3]?C:PAPER,INK,r[3]?2:1)+text(355,y+12,r[2],{a:'middle',s:12,b:1}):'')+cross(410,y+7)}).join(''),{w:on?3:2})};
 const wk=['수','목','금','토','일','월','화'],dn=[30,31,1,2,3,4,5],ev=[2,1,1,0,0,0,0];
 const strip=wk.map((d,i)=>{const x=24+i*57;return(i?'':poly([[x-4,56],[x+46,56],[x+46,101],[x-4,101]],k.dark?C:INK))+text(x+21,72,d,{a:'middle',s:12,b:1,c:i?GREY:k.dark?INK:C})+text(x+21,93,dn[i],{a:'middle',s:18,h:1,c:i||k.dark?INK:PAPER})+[...Array(ev[i])].map((_,j)=>`<rect x="${x+21-ev[i]*5+j*10+1}" y="96" width="8" height="3" fill="${i?INK:k.dark?INK:C}"/>`).join('')}).join('');
 const last=between(k,480,0,594,1);const n=last.length/2;for(let i=n;i<last.length;i++)last[i]=[...last[i]];if(!k.bolt){last[2]=[430,590];last[3]=[10,590]}else last.splice(4,4,[430,590],[10,590]);
 return pageOf(k,440,600)+panel(k,C,top,text(24,42,'일정',{s:28,h:1})+text(88,42,'4개 남음',{s:13,c:GREY,b:1})+poly([[184,18],[362,18],[362,46],[184,46]],PAPER,INK,2)+text(194,37,'내일 3시 치과',{c:GREY,s:13})+button(366,18,54,28,'추가',1,C)+strip,{w:3,lace:0})
 +day(118,1,242,'30','오늘',[['오후 3시','회의','3시간 뒤',1],['오후 7시 30분','저녁 약속','']],1)
 +day(242,2,324,'31','목요일',[['오후 3시','치과 예약','내일',0]],0)
 +day(324,3,402,'1','금요일',[['오전 10시','주간 보고','캘린더',0]],0)
 +panel(k,C,between(k,402,4,480,0),text(24,436,'그다음',{s:18,h:1})+text(24,458,'2주 동안 비어 있어요',{s:13,c:GREY}),{w:1.5})
 +panel(k,C,last,field(k,10,480,430,114,k.dark?INK:C)+face(id,'happy',104,548,.66),{w:3})
 +balloon(196,496,216,72,[166,556],{root:.5,kind:id==='akane'?'angry':id==='sakura'||id==='hinata'?'joy':'normal',halo:1})+k.plan.map((t,i)=>text(304,528+i*20,t,{a:'middle',b:1,s:13})).join('')}

/* Price: the assistant stands inside the panel of the item that hit its target */
function priceWin(id,m={}){const k=KIT[id],C=SPOT[id],top=between(k,6,0,112,1);top[0]=[10,10];top[1]=[430,10];if(k.bolt)top.splice(2,4,...edge(k,108,1,10,430).reverse());
 const line=(x,y,v)=>`<polyline points="${v.map((q,i)=>`${x+i*15},${y+q}`).join(' ')}" fill="none" stroke="${INK}" stroke-width="3" stroke-linejoin="round"/><circle cx="${x+(v.length-1)*15}" cy="${y+v.at(-1)}" r="5" fill="${C}" stroke="${INK}" stroke-width="2.5"/>`;
 const it=(y,n,p,g,q,v)=>text(26,y,n,{s:15,b:1})+text(26,y+34,p,{s:28,h:1})+text(26,y+55,g,{s:13,c:GREY})+`<rect x="26" y="${y+63}" width="200" height="7" fill="none" stroke="${INK}" stroke-width="1.5"/><rect x="26" y="${y+63}" width="${200*q}" height="7" fill="${INK}"/>`+line(296,y+20,v)+cross(410,y-5);
 const kind=id==='akane'?'angry':id==='hinata'||id==='nuri'||id==='sakura'?'joy':'normal';
 return pageOf(k,440,600)+panel(k,C,between(k,112,1,360,2),(k.motif==='dot'||k.motif==='slash'||k.motif==='diamond'?focus(310,250,128,122,PAPER,k.motif==='diamond'?60:110):field(k,10,110,430,250,PAPER))+face(id,'happy',322,242,1.02),{fill:C,w:4})
 +panel(k,C,top,text(24,46,'최저가',{s:30,h:1})+text(122,46,'3개 보는 중',{s:13,c:GREY,b:1})+input(24,62,308,'상품 이름이나 링크')+button(338,62,78,32,'추가',1,C),{w:3,lace:1})
 +balloon(20,132,206,62,[250,206],{root:.5,kind,halo:1})+k.price.map((t,i)=>text(123,159+i*19,t,{a:'middle',b:1,s:13})).join('')
 +poly([[22,212],[226,212],[218,340],[22,340]],PAPER,INK,3)+text(34,236,'무선 이어폰',{b:1})+text(33,276,'41,900원',{s:40,h:1})+text(34,298,'목표보다 3,100원 싸요',{s:13,b:1})+button(34,307,70,25,'열기',1,C)+text(150,324,'지우기',{s:13,c:GREY})
 +fitSfx(k.hit.length>3?272:292,346,k.hit,48,-8,PAPER,INK,9)
 +panel(k,C,between(k,360,2,478,3),it(392,'27인치 모니터','238,000원','목표까지 18,000원',.92,[8,20,14,14,26,18,18]))
 +panel(k,C,(()=>{const p=between(k,478,3,594,0);if(!k.bolt){p[2]=[430,590];p[3]=[10,590]}else p.splice(4,4,[430,590],[10,590]);return p})(),it(509,'커피 원두 1kg','19,800원','목표까지 1,800원',.9,[22,22,10,16,4,12,8]))}
