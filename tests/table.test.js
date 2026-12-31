// 실행: node --test tests/table.test.js   (모든 숫자와 코드는 가상입니다)
const fs = require('fs'), path = require('path'), assert = require('assert'), test = require('node:test');
const src = n => fs.readFileSync(path.join(__dirname, '../src', n), 'utf8'), eq = assert.strictEqual, near = (a, b) => assert(Math.abs(a - b) < 1e-6, `${a} ≠ ${b}`);
const DAY = 864e5, base = Date.parse('2026-01-01T00:00:00+09:00'), T = 60, C = [4000, .1, 2000, 10000];
const spec = (pid, id, pn, on, x = {}) => ({ c: '', l: pn, k: 'w', b: '가상', f: false, cost: C, raw: C, how: '정리본', id, pid, pn, on, sku: 'S' + id, gr: 'NEW', nid: '', al: pn, ...x });
const load = (X = {}) => {
  const f = new Function('module', `let M,S={per:'d7',sp:'',w:''},C='';const document={};${src('metrics.js')};${src('model.js')};${src('table.js')};return{boot(x){M=shape(x,true);setup();return M},sum,rowsOf,scope:pick,merge,groups,csvRows,csvText,prior,delta,adKind,legacy,avg,fresh,costK,optN,sortR,gr:()=>GR,ix:()=>IX}`);
  const A = f({}), D = { now: base + T * DAY + 10.5 * 36e5, base, done: T - 1, files: [], L: [], sh: [], ads: [], specs: [], part: [], desk: { po: [], paid: [], cash: [] }, set: { '전환 잠정기간': 14, '판단 최소 클릭수': 20, '판단 최소 광고비': 10000, '발주 소요일': 14, '안전재고': 14, '목표 재고': 56 }, good: { 판매: null, 재고: null }, adr: .03, promo: .07, month: {}, fx: {}, real: {}, ...X };
  A.M = A.boot(D); return A;
};
const daily = (i, q, a, d0 = 1, d1 = T - 1, h = 9) => Array.from({ length: d1 - d0 + 1 }, (_, k) => [(d0 + k) * 24 + h, i, q, a * q, 1]);
const stock = (i, q) => Array.from({ length: T + 1 }, (_, d) => [d, i, q]), W = [T - 7, T - 1];
const ids = R => R.flatMap(r => r.I.map(s => s.i)), tot = (R, k) => R.reduce((n, r) => n + (r.A[k] || 0), 0);

test('이름이 같아도 등록상품 ID가 다르면 나누고, 같은 ID는 이름이 바뀌어도 하나로 묶는다', () => {
  const A = load({ specs: [spec('100', '1', '접이식 우산', '검정'), spec('200', '2', '접이식 우산', '검정'), spec('100', '3', '새 접이식 우산', '흰색')], L: [...daily(0, 1, 1e4, 1, 30), ...daily(1, 1, 1e4), ...daily(2, 1, 1e4)].sort((a, b) => a[0] - b[0]) });
  eq(A.gr().length, 2); const g = A.gr().find(g => g.pid === '100'); eq(g.I.length, 2); eq(g.nm, '새 접이식 우산'); eq(A.scope('', '접이식 우산 100').length, 1);
});
test('ID가 없으면 이름이 같아도 합치지 않는다', () => { const A = load({ specs: [spec('', '', '접이식 우산', ''), spec('', '', '접이식 우산', '')], L: [...daily(0, 1, 1e4), ...daily(1, 1, 1e4)] }); eq(A.gr().length, 2); eq(A.csvRows(A.rowsOf(A.gr(), 'p', ...W), 'p', ...W)[1][1], '코드 확인'); });
test('검색은 등록상품·옵션·SKU ID와 이름, 별칭을 찾고 여럿이면 모두 남긴다', () => {
  const A = load({ specs: [spec('100', '11', '가상 보관함', '투명', { al: '옛 정리함' }), spec('200', '22', '가상 보관함', '검정')], L: [...daily(0, 1, 1e4), ...daily(1, 1, 1e4)] });
  for (const [q, n] of [['100', 1], ['22', 1], ['S11', 1], ['옛 정리함', 1], ['보관함 가상', 2], ['없는 것', 0]]) eq(A.scope('', q).length, n, q);
});
test('상품별 합계 = 옵션별 합계 = 전체 − 미배분. 광고 보고서에 이을 수 없는 비용은 미배분', () => {
  const A = load({ specs: [spec('100', '1', '가', 'A'), spec('100', '2', '가', 'B'), spec('200', '3', '나', 'C', { cost: null, raw: null })], L: [...daily(0, 3, 1e4), ...daily(1, 1, 9e3), ...daily(2, 2, 5e3)].sort((a, b) => a[0] - b[0]), ads: [[T - 3, 0, '검색', 100, 10, 5000, 1, 1e4, 1, 1e4]], adlost: [[T - 3, 1000]] });
  const P = A.rowsOf(A.gr(), 'p', ...W), O = A.rowsOf(A.gr(), 'o', ...W), all = A.sum([0, 1, 2], ...W);
  for (const k of ['net', 'q', 'pf', 'ad', 'mk', 'un']) near(tot(P, k), tot(O, k)); near(all.lost, 1100); near(tot(P, 'ad') + all.lost, all.ad); near(tot(P, 'pf') - all.lost, all.pf); near(tot(P, 'net'), all.net);
  eq(new Set(ids(O)).size, ids(O).length); eq(P.length, 2); eq(O.length, 3);
});
test('원가를 모르는 매출은 이익과 이익률의 분모에서 함께 뺀다', () => {
  const A = load({ specs: [spec('100', '1', '가', 'A'), spec('100', '2', '가', 'B', { cost: null, raw: null })], L: [...daily(0, 1, 1e4), ...daily(1, 1, 1e4)].sort((a, b) => a[0] - b[0]) }), [r] = A.rowsOf(A.gr(), 'p', ...W), only = A.sum([0], ...W);
  near(r.A.pf, only.pf); near(r.A.rt, only.rt); near(r.A.un, 7 * 1e4 * 6 / 7); eq(A.costK(r), '일부 누락'); assert(r.W.has('miss')); eq(A.rowsOf(A.gr(), 'o', ...W).find(r => !r.I[0].cost).A.pf, null);
});
test('일부 품절: 가장 급한 옵션과 규격, 남은 조치 수를 보인다', () => {
  const A = load({ specs: [spec('100', '1', '가', '대형'), spec('100', '2', '가', '소형'), spec('100', '3', '가', '중형')], L: [...daily(0, 1, 1e4), ...daily(1, 2, 1e4), ...daily(2, 1, 1e4)].sort((a, b) => a[0] - b[0]), sh: [...stock(0, 10), ...stock(1, 5).map(r => r[0] === T ? [T, 1, 0] : r), ...stock(2, 60)] }), [r] = A.rowsOf(A.gr(), 'p', ...W);
  eq(A.optN(r.g, r.u), '소형'); eq(r.state, '품절'); eq(r.ud, 0); eq(r.T[0].t, '42개 발주 검토'); eq(r.T[0].s.on, '소형'); eq(r.T.length, 2); eq(r.stock, 70); eq(r.W.size, 1);
});
test('입고 예정은 현재고에 더하지 않고, 날짜를 모르는 발주가 있으면 권장 수량을 숨긴다', () => {
  const X = { specs: [spec('100', '1', '가', 'A')], L: daily(0, 2, 1e4), sh: stock(0, 10) }, A = load({ ...X, eta: [[0, T + 3, 200]] }), [r] = A.rowsOf(A.gr(), 'p', ...W);
  eq(r.stock, 10); eq(r.inq, 200); eq(r.inD, 3); assert(!r.W.has('buy')); const B = load({ ...X, audit: { day:'2026-03-02', cn:[[0,'가',100,null]], wing:[] } }), [q] = B.rowsOf(B.gr(), 'p', ...W); eq(q.act, '입고일 확인'); const D = load(X), [z] = D.rowsOf(D.gr(), 'p', ...W); eq(z.act, '32개 발주 검토');
});
test('날짜를 모르는 발주분이 같은 묶음의 다른 색에 붙어 있으면 새 수량을 권하지 않는다', () => {
  const A = load({ specs: [spec('100', '1', '가', '검정', { oi: 5 }), spec('100', '2', '가', '흰색', { oi: 5 }), spec('200', '3', '나', '', { oi: 6 })], L: [...daily(0, 2, 1e4), ...daily(1, 2, 1e4), ...daily(2, 2, 1e4)].sort((a, b) => a[0] - b[0]), sh: [...stock(0, 10), ...stock(1, 10), ...stock(2, 10)], audit: { day:'2026-03-02', cn:[[0,'가',100,null]], wing:[] } }), O = A.rowsOf(A.gr(), 'o', ...W);
  eq(O.map(r => r.act).join(), '입고일 확인,발주분 규격 확인,32개 발주 검토');
});
test('반품 등급은 발주 검토에 넣지 않는다', () => { const A = load({ specs: [spec('100', '1', '가', 'A', { gr: '반품-상' })], L: daily(0, 1, 1e4), sh: stock(0, 1).map(r => r[0] === T ? [T, 0, 0] : r) }), [r] = A.rowsOf(A.gr(), 'p', ...W); assert(!r.W.has('buy')); eq(r.state, '품절'); });
test('판매량 0: 평균가 없음, 비교는 신규·비교 불가·판매 없음을 구분', () => {
  const A = load({ specs: [spec('1', '1', '가', ''), spec('2', '2', '나', ''), spec('3', '3', '다', '')], L: [...daily(0, 1, 1e4, 1, 20), ...daily(1, 1, 1e4, T - 5), ...daily(2, 1, 1e4, 1, 20), ...daily(2, 1, 1e4, T - 2)].sort((a, b) => a[0] - b[0]), sh: [...stock(0, 5), ...stock(1, 5), ...stock(2, 5)] }), R = A.rowsOf(A.gr(), 'p', ...W), d = i => A.delta(A.prior([i], ...W), 'net', A.fresh([A.M.specs[i]], W[0])).t;
  eq(A.avg(R[0].A), null); near(A.avg(R[1].A), 1e4); eq(R[0].state, '판매 없음'); eq(d(0), '판매 없음'); eq(d(1), '신규'); eq(d(2), '비교 불가'); eq(A.prior([0], 2, 8), null);
});
test('광고비 구분: 실측·배부·추정·미배분. 근거가 없으면 0원으로 쓰지 않는다', () => {
  const X = { specs: [spec('1', '1', '가', ''), spec('2', '2', '나', '')], L: daily(0, 1, 1e4), sh: [...stock(0, 5), ...stock(1, 5)] }, k = (x, i, w = W) => { const A = load({ ...X, ...x }); return A.adKind(A.sum([i], ...w), ...w); };
  eq(k({}, 0), '추정'); eq(k({}, 1), '미배분'); eq(k({ bill: Array.from({ length: T }, (_, d) => [d, 700]) }, 0), '배부'); eq(k({ files: [{ 유형: '상품광고', 기간: [0, T - 1] }] }, 1), '실측');
  const A = load(X), c = A.csvRows(A.rowsOf(A.gr(), 'p', ...W), 'p', ...W), i = c[0].indexOf('광고비'); eq(c.find(r => r[1] === '2')[i], '');
});
test('오늘은 지난 정각까지만 견준다', () => { const A = load({ specs: [spec('1', '1', '가', '')], L: [...daily(0, 1, 1e4), ...daily(0, 5, 1e4, 1, T - 1, 15), ...daily(0, 1, 1e4, T, T)].sort((a, b) => a[0] - b[0]) }), p = A.prior([0], T, T); eq(p.H, 10); eq(p.c.q, 1); eq(p.p.q, 1); });
test('CSV는 표와 같은 줄만 넣고 부모와 옵션을 섞지 않으며 수식을 막는다', () => {
  const A = load({ specs: [spec('100', '1', '=가', 'A'), spec('100', '2', '=가', 'B'), spec('200', '3', '나', 'C')], L: [...daily(0, 1, 1e4), ...daily(1, 1, 1e4), ...daily(2, 1, 1e4)].sort((a, b) => a[0] - b[0]), sh: [...stock(0, 1), ...stock(1, 99), ...stock(2, 99)] }), col = (c, n) => c.slice(1).reduce((s, r) => s + (+r[c[0].indexOf(n)] || 0), 0);
  const p = A.csvRows(A.rowsOf(A.gr(), 'p', ...W), 'p', ...W), o = A.csvRows(A.rowsOf(A.gr(), 'o', ...W), 'o', ...W); eq(p.length, 3); eq(o.length, 4); eq(col(p, '순매출'), col(o, '순매출')); eq(o[1][4], '1');
  const w = A.rowsOf(A.gr(), 'o', ...W).filter(r => r.W.has('buy')); eq(A.csvRows(w, 'o', ...W).length, w.length + 1); assert(A.csvText(p).includes('"\'=가"'));
});
test('이름으로 묶던 때의 링크를 등록상품으로 잇는다', () => { const A = load({ specs: [spec('100', '1', '원문 이름', 'A', { al: '접이식 미니 우산 검정' }), spec('200', '2', '다른 것', 'B')], L: daily(0, 1, 1e4) }); eq(A.legacy('가상 접이식 미니 우산').map(g => g.pid).join(), '100'); });
test('캠페인 청구액은 광고한 옵션에만 붙고, 합계는 청구액과 같다', () => {
  const d = T - 1, A = load({ specs: [spec('100', '1', '가', 'A'), spec('200', '2', '나', 'B')], L: [...daily(0, 3, 1e4), ...daily(1, 1, 9e3)].sort((a, b) => a[0] - b[0]), bill: [[d - 1, 700], [d, 1000]], camp: [[d, 0, 800, 0], [d, null, 200, 1]], camps: ['가상 1', '가상 2'], campDay: [d] });
  near(A.sum([0], d, d).ad, 880); near(A.sum([1], d, d).ad, 0); const s = A.sum([0, 1], d, d); near(s.lost, 220); near(s.ad, 1100);
  eq(A.adKind(A.sum([1], d, d), d, d), '캠페인'); near(A.sum([0, 1], d - 1, d - 1).ad, 770); eq(A.adKind(A.sum([0], d - 1, d), d - 1, d), '일부 배부');
});

test('검증 전 발주와 과거 스냅샷은 권장 수량을 막지 않는다',()=>{
  for (const audit of [null,{day:'2026-02-01',cn:[[0,'가',100,null]],wing:[]}]) {
    const A=load({specs:[spec('100','1','가','A')],L:daily(0,2,1e4),sh:stock(0,10),order:{대기:[[0,'가',100,'',T-5,true]]},audit});
    const [r]=A.rowsOf(A.gr(),'p',...W);eq(r.wait,0);eq(r.act,'32개 발주 검토');
  }
});
test('같은 옵션의 CN 잔량과 WING은 분리하며 과거 ETA를 대체한다',()=>{
  const A=load({specs:[spec('100','1','가','A')],L:daily(0,2,1e4),sh:stock(0,10),eta:[[0,T+1,99]],audit:{day:'2026-03-02',cn:[[0,'가',4,null]],wing:[[0,'가',7,T+2]]}});
  const [r]=A.rowsOf(A.gr(),'p',...W);eq(r.inq,7);eq(r.wait,4);eq(r.inD,2);
});
test('입고 자료가 없으면 지난 도착 예정과 CN 주문량을 참고로만 보인다', () => {
  const X = { specs: [spec('100', '1', '가', 'A')], L: daily(0, 2, 1e4), eta: [[0, T - 1, 50]], realDay: '2026-02-20', order: { 대기: [], 참고: [[0, 100]] } }, flat = Array.from({ length: T + 1 }, (_, d) => [d, 0, 200 - 2 * d]);
  const A = load({ ...X, sh: flat }), s = A.M.specs[0], [r] = A.rowsOf(A.gr(), 'p', ...W); eq(s.ref, 100); eq(JSON.stringify(s.late), '[[-1,50]]'); eq(r.inq, 0); eq(r.wait, 0);
  const B = load({ ...X, sh: flat.map(x => x[0] >= T - 1 ? [x[0], 0, x[2] + 50] : x) }); eq(B.M.specs[0].late.length, 0);
  const C2 = load({ ...X, sh: flat, audit: { day: '2026-03-02', cn: [], wing: [] } }); eq(C2.M.specs[0].ref, 0); eq(C2.M.specs[0].late.length, 0);
});
test('폴더에 넣은 입고 파일: WING과 CN을 따로 보고, 7일까지 쓰고, 날짜 모르는 물량은 권장 수량에서 뺀다', () => {
  const X = { specs: [spec('100', '1', '가', 'A')], L: daily(0, 2, 1e4), sh: stock(0, 10), order: { 대기: [], 참고: [[0, 100]] } }, go = audit => { const A = load({ ...X, audit }); return [A.M, A.rowsOf(A.gr(), 'p', ...W)[0]] }, day = '2026-03-02';
  let [m, r] = go({ day, at: { wing: T - 3 }, cn: [], wing: [[0, '가', 12, T - 1]] }); eq(m.on.wing, true); eq(m.on.cn, false); eq(m.specs[0].ref, 100); eq(JSON.stringify(m.specs[0].late), '[[-1,12]]'); eq(r.act, '20개 발주 검토'); eq(r.wait, 0);
  [m, r] = go({ day, at: { wing: T, cn: T }, cn: [[0, '가', 40, null]], wing: [[0, '가', 5, T + 2]] }); eq(r.wait, 40); eq(r.qty, 0); eq(r.inq, 5); eq(m.specs[0].ref, 0);
  [m, r] = go({ day, at: { wing: T - 8 }, cn: [], wing: [[0, '가', 12, T - 1]] }); eq(m.on.wing, false); eq(m.auditFresh, false); eq(r.act, '32개 발주 검토');
});
