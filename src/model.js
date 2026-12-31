/* 운영 화면(ops.html)과 통합 화면(one.html)이 함께 쓰는 자료 모양과 계산. build.py가 두 화면에 넣습니다. */
const $=i=>document.getElementById(i),DAY=864e5,E=s=>String(s??'').replace(/[&<>"]/g,c=>'&#'+c.charCodeAt()+';'),f=n=>Math.round(n||0).toLocaleString('ko-KR').replace(/^-0$/,'0').replace('-','−'),pc=(n,d=1)=>n==null?'계산 불가':(n*100).toFixed(d)+'%',man=x=>{const v=Math.abs(x),s=x<0?'−':'';return v>=1e8?s+(v/1e8).toFixed(2)+'억원':v>=995e3?s+f(v/1e4)+'만원':v>=1e4?s+(v/1e4).toFixed(1)+'만원':s+f(v)+'원'};
const mem={get:k=>{try{return localStorage.getItem(k)}catch{}},set:(k,v)=>{try{localStorage.setItem(k,v)}catch{}}};
/* 실제 자료와 가상 자료를 같은 모양 M으로 맞춥니다 */
const shape=(X,demo)=>{const m={...X,demo,today:Math.floor((X.now-X.base)/DAY),Y:X.done,first:demo?0:1,L:X.L.map(r=>({h:r[0],d:Math.floor(r[0]/24),s:r[1],q:r[2],a:r[3],n:r[4]||0})),ads:X.ads.map(r=>({d:r[0],s:r[1],p:r[2],i:r[3],c:r[4],cost:r[5],q1:r[6],a1:r[7],q:r[8],a:r[9]}))};
 const fk=Object.keys(X.fx||{}).sort(),mc={};m.mc=(i,k)=>{const c=X.specs[i].raw;if(!c||!fk.length)return null;const z=fk.includes(k)?k:k<fk[0]?fk[0]:fk.at(-1);return mc[i+z]||=[c[0],(c[1]*X.fx[z][0]+X.fx[z][2])/1.1,c[2]*X.fx[z][1]/1.1]};{const km={};m.L.forEach(l=>{const k=km[l.d]||=new Date(X.base+l.d*DAY+324e5).toISOString().slice(0,7);l.c=m.mc(l.s,k)})}m.lm=l=>{const c=l.c||m.specs[l.s].cost;return c?K.pnl([l],m.specs).pre:null};m.fit=fk.length>0;
 m.known=new Set(m.ads.map(r=>r.d));X.files.filter(r=>r.유형=='상품광고').forEach(r=>{for(let d=r.기간[0];d<=r.기간[1];d++)m.known.add(d)});m.lastAd=m.known.size?Math.max(...m.known):null;
 const late=t=>t?(Date.now()-Date.parse(t))/6e4:1/0;m.ok={sale:demo||late(X.good.판매)<75,stock:demo||late(X.good.재고)<75};m.late=late;
 const sold={},seen={};m.L.forEach(l=>{const x=sold[l.s]||={};x[l.d]=(x[l.d]||0)+l.q});m.sh.forEach(([d,s,q])=>{(seen[s]||={})[d]=q});m.sold=sold;m.seen=seen;m.stockDay=m.sh.length?Math.max(...m.sh.map(r=>r[0])):null;
 m.adr=X.adr??.04;m.promo=X.promo??.07;m.ages=new Map((X.age||[]).map(r=>[r[0],r.slice(1)]));const rd=X.realDay?Math.round((Date.parse(X.realDay+'T00:00:00Z')-324e5-X.base)/DAY):null;
 /* 맥에서 맞춘 자료는 그날만, 폴더에 넣은 파일은 7일까지 씁니다. 파일은 WING과 CN의 날짜를 따로 봅니다 */
 const au=X.audit,hasK=k=>!!au&&(!au.at||au.at[k]!=null);m.on={};for(const k of['wing','cn'])m.on[k]=hasK(k)&&(au.at?m.today-au.at[k]<=7:au.day===new Date(X.now+324e5).toISOString().slice(0,10));m.has={wing:hasK('wing'),cn:hasK('cn')};
 m.auditFresh=!!au&&['wing','cn'].every(k=>!m.has[k]||m.on[k]);
 m.specs.forEach((s,i)=>{s.i=i;const x=sold[i]||{},y=seen[i]||{};s.n=s.c?(s.k=='m'?(s.c[2]=='A'?'맥북 에어 ':'맥북 프로 '):'필름 ')+s.l:s.l;s.t=s.n.length>19?s.n.slice(0,11).trim()+'…'+s.n.slice(-7).trim():s.n;s.stock=y[m.stockDay]??null;s.d7=K.demand(x,y,m.Y,7,m.first);s.d28=K.demand(x,y,m.Y,28,m.first);s.left=K.stockDays(s.stock,s.d28.v);s.u=s.cost?K.unit(s.cost):null;if(s.cost){const c=s.cost,k=1-c[1]*1.1-m.adr-m.promo;s.v=s.u-c[3]*(m.adr+m.promo);s.low=k>0?(c[0]+c[2]*1.1)/k:null;s.floor=k>0?c[2]*1.1/k:null;s.cu=c[3]*(1-c[1]*1.1-m.adr)-c[2]*1.1}else s.v=null;s.old=m.ages.get(i)||null;s.part=m.part.includes(i);
  const po=m.desk.po.filter(r=>s.c&&s.main!==false&&r[0]==s.c);s.po=po;s.lead=po.filter(r=>r[6]!=null).at(-1)?.[6]??m.set['발주 소요일'];s.safe=po.filter(r=>r[7]!=null).at(-1)?.[7]??m.set['안전재고'];s.goal=m.set['목표 재고'];s.inb=po.filter(r=>r[5]=='확정'&&r[4]==null&&r[3]>=m.today&&r[2]>0).map(r=>[r[3]-m.today,r[2]]);s.over=po.filter(r=>r[5]=='확정'&&r[4]==null&&r[3]!=null&&r[3]<m.today).length;
  s.wait=(m.on.cn?au.cn:[]).filter(r=>r[0]===i);
  s.verified=m.has.wing;s.way=K.add(s.wait,r=>r[2]);s.maybe=0;
  const wing=(m.on.wing?au.wing:[]).filter(r=>r[0]===i);
  s.eta=(m.has.wing?wing.filter(r=>r[3]!=null).map(r=>[r[3]-m.today,r[2]]):
    (X.eta||[]).filter(r=>r[0]===i&&r[1]>=m.today).map(r=>[r[1]-m.today,r[2]])).sort((a,b)=>a[0]-b[0]);
  /* 입고 자료가 오기 전에는 지난 도착 예정과 CN 주문량을 따로 보여 주기만 합니다. 판단에는 쓰지 않습니다 */
  s.ref=m.has.cn?0:K.add((X.order?.참고||[]).filter(r=>r[0]===i),r=>r[1]);s.late=s.eta.filter(r=>r[0]<0);
  /* 날짜가 없거나 예정일이 지난 물량. 오기는 하지만 언제인지 몰라 권장 수량에서만 뺍니다 */
  s.hang=m.on.wing?K.add(wing.filter(r=>r[3]==null||r[3]<m.today),r=>r[2]):0;
  if(!m.has.wing){let got=0;const x=seen[i]||{},y=sold[i]||{};if(rd!=null)for(let d=rd+1;d<=m.stockDay;d++)if(x[d]!=null&&x[d-1]!=null){const z=x[d]-x[d-1]+(y[d]||0);if(z>=5)got+=z}for(const e of(X.eta||[]).filter(r=>r[0]===i&&r[1]<m.today)){const q=Math.max(0,e[2]-got);got=Math.max(0,got-e[2]);if(q)s.late.push([e[1]-m.today,q])}}
  if(m.on.wing&&wing.length)s.inb=s.eta.filter(r=>r[0]>=0);
  s.run=K.runway(s.stock,s.d28.v,s.inb);s.dead=s.run?K.deadline(s.run.end,s.lead,s.safe):null;
  s.buy=s.stock==null?null:K.reorder(s.d28.v,s.goal,s.stock,K.add(s.inb,r=>r[1]))});
 m.more=X.more||{price:[],coupon:[],pay:{},ask:[],at:{},bad:{}};m.back2=X.back;m.back=X.files.filter(r=>r.유형=='반품');m.ship=X.files.filter(r=>r.유형=='배송');m.due=X.files.filter(r=>r.유형=='지급 명세').flatMap(r=>r.줄).sort((a,b)=>a[1]-b[1]);m.kws=X.files.filter(r=>r.종류=='광고').sort((a,b)=>b.기간[1]-a.기간[1]);return m};
const date=d=>new Date(M.base+d*DAY+324e5),iso=d=>date(d).toISOString().slice(0,10),sd=d=>date(d).getUTCMonth()+1+'/'+date(d).getUTCDate(),md=d=>`${date(d).getUTCMonth()+1}월 ${date(d).getUTCDate()}일`,dow=d=>(date(d).getUTCDay()+6)%7,WD='월화수목금토일',idx=s=>Math.round((Date.parse(s)-324e5-M.base)/DAY),span=(a,b)=>`${md(a)}~${md(b)}`,ym=s=>s.replace(/^(\d+)-0?(\d+)$/,'$1년 $2월');
const inW=s=>!S.w||s.b==S.w,hit=i=>(S.sp===''||i==S.sp)&&inW(M.specs[i]),range=()=>{const Y=M.Y;if(S.per=='d7')return[Y-6,Y];if(S.per=='x'&&S.a){const a=Math.max(M.first,Math.min(idx(S.a),Y)),b=Math.min(Y,Math.max(a,idx(S.b||iso(Y))));return[a,b]}return[Y-29,Y]};
/* 취소된 주문은 매출, 원가, 수수료가 모두 생기지 않는다고 보고 합계에 KR을 곱합니다. 개당 값은 그대로입니다 */
const CR=500/3500,KR=1-CR;
const calc=(a,b,i=S.sp)=>{const ok=x=>i===''?inW(M.specs[x]):x==i,L=M.L.filter(l=>l.d>=a&&l.d<=b&&ok(l.s)),A=M.ads.filter(r=>r.d>=a&&r.d<=b&&ok(r.s));let n=0;for(let d=a;d<=b;d++)n+=!M.known.has(d);const p=K.pnl(L,M.specs,K.add(A,r=>r.cost),n);for(const k of['income','cogs','fee','gros','pre'])p[k]*=KR;p.net=p.net==null?null:p.pre-p.ad;p.rate=p.net==null?null:K.div(p.net,p.income);p.cost=K.add(A,r=>r.cost);p.miss=n;p.n=b-a+1;return p};
/* 취소 뺀 매출. 결제 매출 3,500만원마다 500만원이 취소된다고 모든 달과 상품에 똑같이 가정합니다 */
const cuts=()=>M.cuts||=Object.fromEntries(Object.keys(M.month).map(k=>[k,{of:()=>CR,est:1}]));
const netOf=(a,b)=>{const g=K.add(M.L.filter(x=>x.d>=a&&x.d<=b&&hit(x.s)),x=>x.a);return g?{v:g*(1-CR),r:CR,est:1}:null};
const est='<span class="tag">가정</span>',CF='결제 매출 × (1 − 14.3%). 3,500만원마다 500만원이 취소된다고 모든 달과 상품에 똑같이 가정합니다';
const chg=(c,unit)=>!c?'':c.fresh?'<span class="up">신규</span>':`<span class="${c.abs>=0?'up':'dn'}">${c.abs>=0?'▲':'▼'} ${unit=='원'?man(Math.abs(c.abs)):f(Math.abs(c.abs))+unit}${c.pct!=null?` (${Math.abs(c.pct*100).toFixed(1)}%)`:''}</span>`;
const tbl=(h,R,c='')=>`<div class="sc"><table class="${c}"><thead><tr>${h.map(x=>`<th class="${x[1]||''}">${x[0]}</th>`).join('')}</tr></thead><tbody>${R.join('')||`<tr><td class="l" colspan="${h.length}">해당하는 자료가 없습니다</td></tr>`}</tbody></table></div>`;
const row=(c,l=[0])=>`<tr>${c.map((x,i)=>`<td class="${l.includes(i)?'l':''}">${x}</td>`).join('')}</tr>`;
const when=()=>M.good.판매?new Date(Date.parse(M.good.판매)+324e5).toISOString().slice(5,16).replace('-','월 ').replace('T','일 '):'확인 안 됨',scope=()=>`쿠팡 로켓그로스, ${S.sp!==''?M.specs[S.sp].n:S.w||'전체 상품'}`;
const top=x=>{if(!(x>0))return 1;const p=10**Math.floor(Math.log10(x));return[1,1.5,2,3,4,5,8,10].find(k=>k*p>=x)*p};
const steps=(R,W,z=1)=>{const mob=W<560,lw=(mob?96:150)*z,vw=(mob?84:110)*z,h=34*z,ty=22*z;let c=0;const J=R.map(([n,v,tot])=>{const x=tot?[0,v]:[c,c+v];c=x[1];return[n,v,tot,Math.min(...x),Math.max(...x)]}),lo=Math.min(0,...J.map(j=>j[3])),hi=Math.max(...J.map(j=>j[4]),1),X=v=>lw+(v-lo)/(hi-lo)*(W-lw-vw);return`<svg height="${J.length*h+6}" viewBox="0 0 ${W} ${J.length*h+6}" role="img" aria-label="단계별 금액">${J.map((j,i)=>`<text class="${j[2]?'v':''}" x="0" y="${i*h+ty}" style="font-size:${13.5*z}px;${j[2]?'':'fill:var(--ink)'}">${E(j[0])}</text><rect x="${X(j[3])}" y="${i*h+6}" width="${Math.max(2,X(j[4])-X(j[3]))}" height="${h-12}" rx="4" fill="${j[2]?C:j[1]<0?'var(--dn)':'var(--up)'}" data-t="<b>${E(j[0])}</b><br>${f(j[1])}원"/>${i<J.length-1?`<path d="M${X(j[2]?j[1]:(j[1]<0?j[3]:j[4]))} ${i*h+h-6}v12" stroke="var(--sub)"/>`:''}<text class="v" x="${W}" y="${i*h+ty}" text-anchor="end">${j[2]||j[1]<0?'':'+'}${man(j[1])}</text>`).join('')}<path d="M${X(0)} 0V${J.length*h}" stroke="var(--line)"/></svg>`};

function pipeline(m){
 const a=m.audit;if(!a)return null;
 const sum=rows=>K.add(rows,r=>r[2]),cn=sum(a.cn),wing=sum(a.wing),D=k=>a.at?.[k]!=null?sd(a.at[k])+' 파일':'';
 return {dw:D('wing'),dc:D('cn'),none:[m.has.wing?'':'WING 입고 파일',m.has.cn?'':'CN 발주 파일'].filter(Boolean).join(', '),cn,wing,total:cn+wing,unmapped:sum([...a.cn,...a.wing].filter(r=>r[0]==null))};
}
function pipelineList(m){
 const v=pipeline(m);if(!v)return '';
 const list=(label,rows,q)=>`<details ${v.none?'open':''}><summary>${label} · ${f(q)}개</summary>${rows.map(([i,n,count,d])=>`<p><span>${E(n)}</span><b>${f(count)}개</b><small>${i==null?'옵션 연결 전':'옵션 연결됨'}${d==null?'':' · '+sd(d)+(d<m.today?' 예정일 지남':'')}</small></p>`).join('')}</details>`;
 return `<div class="pan eta"><h2>${v.none?m.has.wing?'쿠팡 도착 예정':'CN 출고 대기':'전체 입고 예상'} · ${E(m.audit.day)} 기준 <b>${f(v.total)}개</b></h2><div>${m.auditFresh?'':m.audit.at?'7일이 지난 파일은 발주 계산에서 뺍니다. 새로 받아 주세요. ':'이전 검증 자료입니다. 현재 발주 계산에서 제외합니다. '}${v.none?`${v.none}이 없어 그만큼 빠져 있습니다. `:''}${v.unmapped?`옵션 연결 전 ${f(v.unmapped)}개도 전체 합계에 포함합니다.`:''}</div>${m.has.wing?list('쿠팡 센터 미입고'+(v.dw&&' ('+v.dw+')'),m.audit.wing,v.wing):''}${m.has.cn?list('CN 출고 대기'+(v.dc&&' ('+v.dc+')'),m.audit.cn,v.cn):''}</div>`;
}
