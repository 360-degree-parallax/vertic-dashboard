/* 첫 화면(one.html) 상품표의 묶기·합계·판정·CSV. 화면을 그리지 않아 tests/table.test.js에서 가상 자료로 검사합니다.
   앞에 metrics.js(K)와 model.js(M, KR, 날짜 함수)가 있어야 합니다. IX는 자료가 바뀌면 비웁니다. */
const WARN={buy:['발주 검토','#e07800'],loss:['적자','#cf2e1d'],ad:['광고 점검','#7a4fd0'],old:['장기재고','#8a6d1f'],miss:['자료 누락','#5e636b']},ORD=['buy','loss','ad','old','miss'],SAFE=7;
let IX=null,GR=[];
const wd=s=>String(s||'').replace(/[,()\[\]]/g,' ').split(/\s+/).filter(Boolean);
/* 키는 채널 + 등록상품 ID, 채널 + 옵션 ID입니다. ID가 없으면 옵션 하나를 따로 두고 「코드 확인」을 답니다. 이름으로는 합치지 않습니다 */
const oid=s=>s.id?String(s.id):'칸'+s.i,gkey=s=>s.pid?'cp:'+s.pid:'cp:옵션:'+oid(s),okey=s=>'cp:'+oid(s),used=s=>/^반품/.test(s.gr||'');
/* 이름으로 묶던 때의 키. 예전 링크와 검색에만 씁니다 */
const oldKey=s=>s.c?(s.k=='m'?'맥북 보안필름':'노트북 보안필름'):s.b+' '+wd(s.al||s.l).slice(0,3).join(' ');
const optN=(g,s)=>s.on||(g.I.length>1?s.l:'')||'단일 옵션',hayO=s=>[s.pn,s.on,s.al,s.n,s.b,oldKey(s),s.id,s.pid,s.sku,s.nid].filter(Boolean).join(' ').toLowerCase();
const groups=()=>{const m=new Map,last=s=>IX?.l[s.i]?.at(-1)?.d??-1;M.specs.forEach(s=>{const k=gkey(s);if(!m.has(k))m.set(k,[]);m.get(k).push(s)});return[...m].map(([k,I],n)=>{const t=I.reduce((x,s)=>last(s)>last(x)?s:x);return{k,n,nm:(t.pn||t.n||'').trim(),b:I[0].b,pid:I[0].pid||'',I,hay:I.map(hayO).join(' ')}})};
const words=q=>q.trim().toLowerCase().split(/\s+/).filter(Boolean),find=(h,q)=>words(q).every(w=>h.includes(w));
const setup=()=>{IX={l:{},a:{},c:{},j:{}};M.cday=new Set((M.campDay||[]).filter(d=>!M.known.has(d)));(M.camp||[]).forEach(r=>{if(M.cday.has(r[0])&&r[1]!=null)(IX.c[r[1]]||=[]).push(r)});M.L.forEach(l=>(IX.l[l.s]||=[]).push(l));M.ads.forEach(x=>(IX.a[x.s]||=[]).push(x));adRate(M.today);M.specs.forEach(s=>IX.j[s.i]=judge(s));/* 날짜를 모르는 발주분이 원가를 함께 쓰는 다른 옵션에 붙어 있으면 어느 규격인지부터 확인합니다 */{const w={};M.specs.forEach(s=>{if(s.oi!=null&&(s.way||s.maybe))w[s.oi]=1});M.specs.forEach(s=>{const j=IX.j[s.i];j.sib=!j.way&&!j.maybe&&!!w[s.oi]})}GR=groups()};
/* 광고 보고서가 없는 날의 광고비 비율(부가세 포함). 캠페인별 청구액이 있는 날은 광고한 옵션에 바로 붙이므로(IX.c) 0입니다. 그 밖에는 그날 청구액 → 그 달 정산 광고비에서 남은 금액 → 최근 정산 비율 순서로 씁니다.
   상품에 이을 수 없는 광고비는 IX.lost에 날짜별로 남깁니다 */
const adRate=d=>{if(!IX.ad){const bill=new Map(M.bill||[]),N={},mk=x=>iso(x).slice(0,7),end=M.realDay?idx(M.realDay):-1,R=IX.ad={},box={},lost=IX.lost={};M.L.forEach(l=>N[l.d]=(N[l.d]||0)+l.a*KR);(M.adlost||[]).forEach(([x,v])=>{if(M.known.has(x))lost[x]=v*1.1});(M.camp||[]).forEach(([x,i,v])=>{if(i==null&&M.cday.has(x))lost[x]=(lost[x]||0)+v*1.1});for(let x=M.first;x<=M.today;x++){if(M.known.has(x))continue;if(M.cday.has(x)){R[x]=[0,0];continue}if(bill.has(x)){if(!N[x])lost[x]=bill.get(x)*1.1;R[x]=[N[x]?bill.get(x)*1.1/N[x]:0,0];continue}const k=mk(x);if(M.real?.[k]&&x<end)(box[k]||=[]).push(x);else R[x]=[M.adr,1]}
 for(const[k,D]of Object.entries(box)){const kn=K.add(M.ads.filter(r=>mk(r.d)==k),r=>r.cost*1.1)+K.add([...bill].filter(r=>mk(r[0])==k),r=>r[1]*1.1),n=K.add(D,x=>N[x]||0),v=n?Math.max(0,M.real[k][4]-kn)/n:0;D.forEach(x=>R[x]=[v,0])}}return IX.ad[d]||[M.adr,1]};
/* 한 기간의 손익. H를 주면 날마다 그 시각 전까지만 셉니다. 모든 옵션을 셀 때만 미배분 광고비(lost)를 더합니다 */
const sum=(ids,a,b,H=24)=>{const r={g:0,q:0,o:0,net:0,cogs:0,fee:0,gros:0,ad:0,adk:0,est:0,sh:0,rp:0,un:0,uq:0,lost:0,cp:0};
 for(const i of ids){for(const l of IX.l[i]||[]){if(l.d<a||l.d>b||H<24&&l.h%24>=H)continue;const n=l.a*KR,c=l.c||M.specs[i].cost;r.g+=l.a;r.q+=l.q;r.o+=l.n;r.net+=n;if(!M.known.has(l.d)){const z=adRate(l.d);r.ad+=n*z[0];if(c)r.adk+=n*z[0];if(M.cday.has(l.d))r.cp=1;else if(z[1])r.est=1;else r.sh=1}if(!c){r.un+=n;r.uq+=l.q;continue}r.cogs+=c[0]*l.q*KR;r.fee+=n*c[1]*1.1;r.gros+=c[2]*1.1*l.q*KR}
  for(const x of IX.a[i]||[])if(x.d>=a&&x.d<=b){const v=x.cost*1.1*H/24;r.ad+=v;r.rp+=v;if(M.specs[i].cost)r.adk+=v}
  for(const x of IX.c[i]||[])if(x[0]>=a&&x[0]<=b){const v=x[2]*1.1*H/24;r.ad+=v;r.cp=1;if(M.specs[i].cost)r.adk+=v}}
 if(ids.length==M.specs.length)for(const x in IX.lost)if(+x>=a&&+x<=b)r.lost+=IX.lost[x]*H/24;r.ad+=r.lost;r.adk+=r.lost;
 r.pr=r.net*M.promo;r.prk=(r.net-r.un)*M.promo;r.mk=r.ad+r.pr;const kn=r.net?1-r.un/r.net:1;r.kn=kn;r.pf=r.net&&kn<.001?null:r.net-r.un-r.cogs-r.fee-r.gros-r.adk-r.prk;r.rt=r.pf==null||!(r.net-r.un)?null:r.pf/(r.net-r.un);return r};
/* 순판매 한 개의 평균가. 취소는 매출과 수량에서 같은 비율로 빠집니다 */
const avg=A=>A.q>0?A.net/(A.q*KR):null;
/* 광고비를 어떻게 알았는지. 보고서가 없는 날이 있는데 나눠 줄 매출도 없으면 0원이 아니라 미배분입니다 */
const adKind=(A,a,b)=>{let u=0,c=0;for(let d=a;d<=b;d++)if(!M.known.has(d)){u++;c+=M.cday.has(d)}if(!u)return'실측';if(A.est)return A.sh||A.rp||A.cp?'일부 추정':'추정';if(A.sh)return A.rp||A.cp?'일부 배부':'배부';if(c==u)return A.rp?'보고서와 캠페인':'캠페인';return A.rp?'일부 실측':'미배분'};
/* 직전 같은 길이의 기간. 오늘이 들어 있으면 오늘은 지난 정각까지만 서로 견줍니다. 자료 시작 전이면 null */
const FL=['g','q','o','net','un','mk','pf'],plus=(x,y)=>Object.fromEntries(FL.map(k=>[k,k=='pf'&&(x.pf==null||y.pf==null)?null:x[k]+y[k]]));
const prior=(ids,a,b)=>{const n=b-a+1;if(a-n<M.first)return null;if(b<M.today)return{c:sum(ids,a,b),p:sum(ids,a-n,a-1)};const H=hourN(),t=M.today;if(n==1)return H?{c:sum(ids,t,t,H),p:sum(ids,t-1,t-1,H),H}:null;return{c:plus(sum(ids,a,t-1),sum(ids,t,t,H)),p:plus(sum(ids,a-n,a-2),sum(ids,a-1,a-1,H)),H}};
const hourN=()=>Math.floor((M.now-M.base)%DAY/36e5);
/* 증감: 숫자, 신규(이번 기간에 첫 판매), 비교 불가(직전 값이 0이거나 자료 시작 전) */
const delta=(P,k,isNew)=>{if(!P)return{t:'비교 불가'};const x=P.c[k],y=P.p[k];if(x==null||y==null)return{t:'비교 불가'};if(!y)return{t:!x?'판매 없음':isNew?'신규':'비교 불가'};return{z:(x-y)/Math.abs(y)}};
/* 광고 판정. 귀속 14일이 지난 최근 7일만 보고, 자료가 한 달보다 오래되면 판정하지 않습니다. 광고비는 부가세를 더해 비교합니다 */
const adWin=()=>{if(M.lastAd==null)return null;const e=Math.min(M.lastAd,M.Y-M.set['전환 잠정기간']);return M.Y-e>30?null:[e-6,e]},beven=s=>{const c=s.cost,r=(s.v+c[3]*M.adr)/c[3];return r>0?1.1/r:null};
const adOf=I=>{if(M.lastAd==null)return null;const w=adWin()||[M.lastAd-29,M.lastAd],R=I.flatMap(s=>IX.a[s.i]||[]).filter(x=>x.d>=w[0]&&x.d<=w[1]),c=K.add(R,x=>x.cost);return c?{w,c,r:K.add(R,x=>x.a)/c}:null};
/* 옵션 하나의 재고 판단. 반품 등급은 새로 발주할 수 없어 발주 검토에서 뺍니다 */
const judge=s=>{const need=s.lead+SAFE,v=s.d28.v||0,j={v,stock:s.stock,need,way:s.way+s.hang,cn:s.way,eta:[...s.inb,...(s.verified?[]:s.eta)].sort((x,y)=>x[0]-y[0]),maybe:s.maybe,qty:0,W:new Set},sold=IX.l[s.i]||[],first=sold.length?sold[0].d:null,last30=sold.some(l=>l.d>M.Y-30);j.left=s.stock==null||!(v>0)?null:s.stock/v;const m28=sum([s.i],M.Y-27,M.Y);j.loss=Math.max(0,s.v||0)*v*KR;
 if(!used(s)&&s.stock!=null&&v>=.1&&(K.runway(s.stock,v,j.eta)?.first??0)<need){j.W.add('buy');j.qty=Math.max(0,Math.ceil(v*need-s.stock-K.add(j.eta.filter(x=>x[0]<=need),x=>x[1]))-j.way)}
 if(s.cost&&s.stock>0&&first!=null&&M.Y-first>=30&&(!last30||j.left>90))j.W.add('old');if(!s.cost&&(m28.q||s.stock>0)||s.stock==null&&m28.q)j.W.add('miss');{const w=adWin();if(w&&s.cost){const R=(IX.a[s.i]||[]).filter(x=>x.d>=w[0]&&x.d<=w[1]),c=K.add(R,x=>x.cost),be=beven(s);if(c>=M.set['판단 최소 광고비']&&be&&K.add(R,x=>x.a)/c<be)j.W.add('ad')}}j.tied=(s.stock||0)*(s.cost?.[0]||0);return j};
/* 옵션 하나의 할 일. 권장 수량은 발주 소요일이 있고 날짜를 모르는 입고가 없을 때만 보입니다 */
const todo=(w,s,j,x)=>w=='buy'?(j.way&&!j.qty||j.maybe)?(j.eta.length?`${sd(M.today+j.eta[0][0])} 입고 예정`:j.way?'입고일 확인':'발주 연결 확인'):j.sib?'발주분 규격 확인':j.qty&&s.lead>0?`${f(j.qty)}개 발주 검토`:j.eta.length?`${sd(M.today+j.eta[0][0])} 입고 예정`:'발주 검토':w=='loss'?`손실 ${man(-x.pf)}`:w=='old'?`${man(j.tied)} 묶임`:w=='ad'?'광고 점검':!s.cost?'원가 없음':'재고 자료 없음';
/* 여러 옵션을 한 줄로. 합계는 옵션을 한 번씩만 더합니다 */
const merge=(g,I,a,b)=>{const ids=I.map(s=>s.i),A=sum(ids,a,b),J=I.map(s=>[s,IX.j[s.i]]),r={g,I,A,k:I.length==1&&g.I.length>1?okey(I[0]):g.k,stock:J.every(x=>x[1].stock==null)?null:K.add(J,x=>x[1].stock||0),v:K.add(J,x=>x[1].v),W:new Set,T:[],tied:K.add(J,x=>x[1].tied),loss:K.add(J.filter(x=>x[1].W.has('buy')),x=>x[1].loss)};
 for(const[s,j]of J){const x=I.length>1?sum([s.i],a,b):A;for(const w of[...j.W,...(x.pf!=null&&x.pf<0&&x.q&&s.cost?['loss']:[])]){r.W.add(w);r.T.push({w,s,j,x,imp:w=='buy'?j.loss:w=='loss'?-x.pf:w=='old'?j.tied:x.net,t:todo(w,s,j,x)})}}
 r.T.sort((x,y)=>ORD.indexOf(x.w)-ORD.indexOf(y.w)||(x.w=='buy'?(x.j.left??1e9)-(y.j.left??1e9):0)||y.imp-x.imp);r.first=r.T[0]?.w||'';r.imp=K.add(r.T.filter(x=>x.w==r.first),x=>x.imp);r.act=r.T[0]?.t||'';
 const B=J.filter(x=>x[1].W.has('buy'));r.left=r.stock==null||!(r.v>0)?null:r.stock/r.v;r.way=K.add(B,x=>x[1].way);r.maybe=K.add(B,x=>x[1].maybe);r.qty=K.add(B.filter(x=>!x[1].maybe&&!x[1].sib),x=>x[1].qty);r.need=I[0].lead+SAFE;r.eta=B.flatMap(x=>x[1].eta).sort((x,y)=>x[0]-y[0]);
 const E1=J.flatMap(x=>x[1].eta).sort((x,y)=>x[0]-y[0]);r.inq=K.add(E1,x=>x[1]);r.inD=E1[0]?.[0]??null;r.wait=K.add(J,x=>x[1].cn);
 /* 소진까지: 파는 옵션 가운데 가장 급한 하나. 새 상품 옵션이 있으면 반품 등급은 보지 않습니다 */
 const N=J.filter(x=>!used(x[0])),U=(N.some(x=>x[1].v>0)?N:J).filter(x=>x[1].v>0&&x[1].stock!=null).sort((x,y)=>x[1].left-y[1].left||y[1].loss-x[1].loss)[0];r.u=U?.[0]||null;r.ud=U?U[1].left:null;r.state=U?U[1].stock==0?'품절':'':r.stock==null?'자료 없음':r.stock==0?'재고 없음':'판매 없음';
 r.lead=r.T[0]?.s||r.u||I.reduce((x,s)=>used(x)&&!used(s)||used(x)==used(s)&&(s.stock||0)>(x.stock||0)?s:x);return r};
const live=r=>r.A.q||r.A.net||r.A.ad||r.stock||r.inq||r.W.size;
/* 판매가 이번 기간에 처음인지 */
const fresh=(I,a)=>{const d=Math.min(...I.map(s=>IX.l[s.i]?.[0]?.d??1/0));return d>=a&&d>M.first};
const SK={nm:r=>r.g.nm,net:r=>r.A.net,q:r=>r.A.q,pf:r=>r.A.pf??-1e15,mk:r=>r.A.mk,stock:r=>r.stock??-1,left:r=>r.ud??1e9};
const sortR=(R,[k,d])=>[...R].sort((x,y)=>(k=='pri'?(x.first?ORD.indexOf(x.first):9)-(y.first?ORD.indexOf(y.first):9)||y.imp-x.imp:k=='nm'?SK.nm(x).localeCompare(SK.nm(y),'ko')*d:(SK[k](x)-SK[k](y))*d)||x.g.n-y.g.n);
/* 상품별 줄과 옵션별 줄. 옵션별은 같은 상품의 옵션을 각각 한 줄로 폅니다 */
const rowsOf=(G,u,a,b)=>(u=='o'?G.flatMap(g=>g.I.map(s=>merge(g,[s],a,b))):G.map(g=>merge(g,g.I,a,b))).filter(live);
const inBr=(g,br)=>!br||g.b==br,pick=(br,q)=>GR.filter(g=>inBr(g,br)&&find(g.hay,q));
/* CSV는 화면의 표와 같은 줄, 같은 순서입니다. 부모와 옵션을 함께 넣지 않습니다. lost는 전체를 볼 때만 있는 미배분 광고비입니다 */
const costK=r=>r.A.pf==null&&r.A.net?'누락':r.A.un>=1?'일부 누락':r.I.some(s=>s.cost&&/추정|시트/.test(s.how||''))?'추정':r.I.some(s=>s.cost)?'확인':'누락';
const csvRows=(R,u,a,b,lost=0)=>{const n=x=>x==null?'':Math.round(x),p=x=>x==null?'':(x*100).toFixed(1)+'%',o=u=='o',H=['채널','등록상품 ID','등록상품명','브랜드',...(o?['옵션 ID','옵션명','등급','SKU ID']:['옵션 수']),'순매출','직전 순매출','판매량','평균가','기여이익','이익률','원가','원가 없는 매출','광고비','체험단비','비용률','광고비 구분','가용재고','입고예정','도착 예정일','소진까지(일)','조치','대상 규격','남은 조치'];
 const L=R.map(r=>{const s=r.I[0],A=r.A,P=prior(r.I.map(s=>s.i),a,b),k=adKind(A,a,b);return['쿠팡',r.g.pid||'코드 확인',r.g.nm,r.g.b,...(o?[s.id||'코드 확인',optN(r.g,s),s.gr||'',s.sku||'']:[r.I.length]),n(A.net),n(P?.p.net),A.q,n(avg(A)),n(A.pf),p(A.rt),costK(r),n(A.un),k=='미배분'?'':n(A.ad),n(A.pr),A.net?p(A.mk/A.net):'',k,r.stock??'',r.inq||'',r.inD==null?'':iso(M.today+r.inD),r.ud==null?'':Math.floor(r.ud),r.act||'유지',r.T[0]?optN(r.g,r.T[0].s):'',Math.max(0,r.T.length-1)]});
 if(lost>=.5){const z=H.map(()=>'');z[0]='쿠팡';z[2]='미배분 광고비';z[H.indexOf('기여이익')]=-n(lost);z[H.indexOf('광고비')]=n(lost);z[H.indexOf('광고비 구분')]='미배분';L.push(z)}return[H,...L]};
const csvText=R=>R.map(r=>r.map(c=>{const t=typeof c=='string'&&/^[=+@\t-]/.test(c)?"'"+c:String(c);return'"'+t.replace(/"/g,'""')+'"'}).join(',')).join('\r\n');
/* 예전 링크(#p=브랜드 이름 세 낱말)를 지금 상품으로 */
const legacy=k=>GR.filter(g=>g.I.some(s=>oldKey(s)==k));
