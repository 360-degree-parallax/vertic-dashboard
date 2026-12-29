// 실행: node tests/metrics.test.js   (모든 숫자는 가상입니다)
const K = require('../src/metrics.js'), assert = require('assert'), eq = assert.strictEqual, near = (a, b, m) => eq(Math.abs(a - b) < 1e-6, true, `${m || ''} ${a} ≠ ${b}`);
let bad = 0;
const test = (n, f) => { try { f(); console.log('통과  ' + n); } catch (e) { bad = process.exitCode = 1; console.log('실패  ' + n + ' : ' + e.message); } };
const S = [{ cost: [4000, .1, 2000, 10000] }, { cost: [3000, .1, 1000, 8000] }, { cost: null }], l = (s, q, a) => ({ s, q, a });

test('ROAS 500%, 손익분기 250%, 2배. 광고 전 손실이면 손익분기 없음', () => { near(K.roas(5e5, 1e5), 5); near(K.breakeven(.4), 2.5); eq(K.breakeven(0), null); eq(K.breakeven(-.1), null); eq(K.roas(5, 0), null); });
test('이익 = 상품 수익 − 원가 − 수수료 − 물류 − 광고비(부가세 포함)', () => { const r = K.pnl([l(0, 10, 105000)], S, 5000); near(r.pre, 10 * K.unit(S[0].cost)); near(r.net, r.pre - 5500); eq(r.held.length, 0); });
test('정산에 맞춘 원가가 있으면 실제 결제 금액에서 뺍니다', () => { const c = [5000, .1, 2000], r = K.pnl([{ ...l(0, 2, 30000), c }], S); near(r.income, 30000); near(r.pre, 30000 - 3300 - 4400 - 10000); });
test('광고비를 모르는 날이 있으면 이익 보류, 광고 전 금액은 유지', () => { const r = K.pnl([l(0, 10, 105000)], S, 0, 3); eq(r.net, null); eq(r.rate, null); eq(r.held.join(), '광고비'); assert(r.pre > 0); });
test('원가를 모르는 판매: 5% 이하는 따로 표시, 넘으면 보류', () => { const a = K.pnl([l(0, 100, 1e6), l(2, 1, 2e4)], S), b = K.pnl([l(0, 10, 1e5), l(2, 2, 2e4)], S); eq(a.held.length, 0); eq(a.ua, 2e4); eq(b.net, null); eq(b.held.join(), '원가'); });
test('재고 0과 모름을 구분하고, 수요 0이면 예측하지 않음', () => { eq(K.stockDays(0, 3), 0); eq(K.stockDays(null, 3), null); eq(K.stockDays(10, 0), null); eq(K.runway(10, 0), null); eq(K.runway(null, 2), null); });
test('일평균: 재고 기록이 있으면 품절일을 빼고, 판매 0인 정상일은 넣음', () => {
  const r = K.demand({ 1: 4, 4: 4 }, { 1: 9, 2: 0, 3: 5, 4: 5 }, 4, 4); near(r.v, 8 / 3); eq(r.days, 3); eq(r.fixed, true);
  const n = K.demand({ 1: 4, 4: 4 }, {}, 4, 4); near(n.v, 2); eq(n.fixed, false); const few = K.demand({ 1: 4, 3: 4 }, { 1: 5 }, 4, 4); near(few.v, 2); eq(few.fixed, false); eq(K.demand({ 1: 4 }, {}, 4, 28, 1).days, 4);
});
test('여러 입고를 날짜순으로 넣어 공백 계산', () => {
  const r = K.runway(10, 2, [[20, 10], [8, 4]]); eq(JSON.stringify(r.gaps), '[[5,8],[10,20]]'); near(r.end, 25); near(r.first, 5);
  const s = K.runway(10, 2, [[3, 10]]); eq(s.gaps.length, 0); near(s.end, 10); near(K.deadline(s.end, 4, 2), 4); eq(K.deadline(10, null, 2), null);
});
test('전기 0은 비율 대신 신규', () => { const c = K.change(5, 0); eq(c.pct, null); eq(c.fresh, true); eq(K.change(5, null), null); near(K.change(-50, -100).pct, .5); });
test('14일이 지나지 않은 주는 비율을 비움', () => { const b = [[1, 10], [10, 50]], r = [[1, 3, 1], [1, 20, 2], [10, 1, 5]]; const a = K.cohort(b, r, 1, 7, 21); eq(a.kept, 9); near(a.rate, .1); const n = K.cohort(b, r, 8, 14, 21); eq(n.ready, false); eq(n.rate, null); eq(n.sent, 50); });
test('입금 미입력과 0원 입금을 구분', () => { const r = K.payouts([['1회', 1, 100], ['2회', 8, 100], ['3회', 15, 100]], [['1회', 1, 90], ['2회', 8, 0], ['3회', 15, null]]); eq(r[0].gap, -10); eq(r[1].gap, -100); eq(r[1].real, 0); eq(r[2].real, null); eq(r[2].gap, null); });
const dow = d => d % 7;
test('자금: 이월, 최저 주, 정산 차감 비용은 한 번만', () => {
  const R = [['기초잔액', 0, 1000, '', '', ''], ['입금', 3, 500, '확정', '', ''], ['매입', 9, 1200, '확정', '', ''], ['광고', 9, 300, '확정', '', '예'], ['입금', 16, 700, '가정', '', '']], r = K.cash(R, [], dow);
  eq(r.weeks[0].bal, 1500); eq(r.weeks[1].bal, 300); eq(r.low.a, 7); eq(r.skipped, 1); eq(r.weeks[2].in, null); eq(r.weeks[2].bal, null); eq(r.weeks.length, 13);
  const g = K.cash(R, [], dow, '가정 포함'); eq(g.weeks[2].bal, 1000); eq(g.weeks[3].bal, null);
});
test('자금: 기초잔액이 없으면 순유입만, 입금 계획이 없으면 지출만', () => {
  const a = K.cash([['입금', 1, 5, '', '', ''], ['기타', 2, 3, '', '', '']], [], dow); eq(a.weeks[0].net, 2); eq(a.weeks[0].bal, null);
  const b = K.cash([['기초잔액', 0, 9, '', '', ''], ['기타', 2, 3, '', '', '']], [], dow); eq(b.income, false); eq(b.weeks[0].out, 3); eq(b.weeks[0].net, null); eq(b.weeks[0].bal, null); eq(K.cash([], [], dow), null);
});
test('자금: 같은 지급회차는 명세와 입력표에서 한 번만', () => { const r = K.cash([['기초잔액', 0, 0, '', '', ''], ['입금', 2, 100, '확정', '1회', '']], [['1회', 2, 110], ['2회', 9, 50]], dow); eq(r.weeks[0].in, 100); eq(r.weeks[1].in, 50); });
test('권장 발주: 재고와 입고 예정을 빼고, 남거나 안 팔리면 0', () => { eq(K.reorder(2, 56, 30, 20), 62); eq(K.reorder(1, 56, 99), 0); eq(K.reorder(0, 56, 0), 0); });
test('이익 폭포: 단계 합계가 이익 차이와 같다. 신규와 단종 포함', () => {
  const r = K.bridge({ a: [10, 1000, 900, 300, 200], c: [2, 100, 100, 40, 20] }, { a: [12, 1080, 1080, 360, 240], b: [3, 300, 270, 90, 60] });
  near(r.vol, 200); near(r.price, -120); near(r.mix, 200); near(r.from + r.vol + r.price + r.mix + r.coupon + r.cogs + r.fee, r.to); near(r.to, 480 + 120);
});
test('네 칸: 기준과 같으면 오른쪽 위. 중앙값과 파레토', () => { eq(K.quad(5, 5, 5, 5), 'tr'); eq(K.quad(4, 6, 5, 5), 'tl'); eq(K.quad(6, 4, 5, 5), 'br'); eq(K.median([3, 1, 2, 10]), 2.5); eq(K.median([]), 0); const p = K.pareto([1, 6, 3, -2], x => x); eq(p.length, 3); near(p[0].share, .6); near(p[2].cum, 1); });
test('취소율: 주문이 적은 상품은 전체 비율, 쿠팡 값이 더 크면 0', () => { const r = K.cutRate([[1, 100, 80], [2, 5, 0], [3, 95, 100]]); near(r.all, .1); near(r.of(1), .2); near(r.of(2), .1); eq(r.of(3), 0); near(r.of(9), .1); eq(K.cutRate([]).of(1), null); });
console.log(bad ? '실패가 있습니다' : '모두 통과');
