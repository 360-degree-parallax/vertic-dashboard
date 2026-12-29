/* 버틱 운영 화면의 계산식. 화면과 검사(tests/metrics.test.js)가 이 파일 하나를 함께 씁니다. */
const K = (() => {
  const add = (a, f) => a.reduce((s, x) => s + f(x), 0);
  const div = (a, b) => b ? a / b : null;

  /* 원가 c = [원가, 수수료율, 그로스비, 판매가]. 수수료와 그로스비에는 부가세 10%를 더합니다. */
  const unit = (c, p = c[3]) => p - p * c[1] * 1.1 - c[2] * 1.1 - c[0];

  /* 한 기간의 손익. 줄 l = {s 규격, d 날짜, q 수량, a 주문금액}, cost = 규격별 직접 연결 광고비(부가세 제외)
     missing = 광고비를 모르는 날 수. 원가를 모르는 판매가 5%를 넘거나 광고비를 모르는 날이 있으면 이익을 계산하지 않습니다. */
  /* 정산에 맞춘 원가 l.c가 있는 줄은 실제 결제 금액에서, 없으면 정리본 판매가에서 뺍니다. */
  function pnl(lines, specs, cost = 0, missing = 0) {
    const r = { q: 0, a: 0, income: 0, cogs: 0, fee: 0, gros: 0, uq: 0, ua: 0, ad: cost * 1.1, held: [] };
    for (const l of lines) {
      const c = l.c || specs[l.s].cost;
      r.q += l.q; r.a += l.a;
      if (!c) { r.uq += l.q; r.ua += l.a; continue; }
      const p = l.c ? l.a : c[3] * l.q;
      r.income += p; r.cogs += c[0] * l.q; r.fee += p * c[1] * 1.1; r.gros += c[2] * 1.1 * l.q;
    }
    r.pre = r.income - r.cogs - r.fee - r.gros;
    r.preRate = div(r.pre, r.income);
    if (r.ua > r.a * .05) r.held.push('원가');
    if (missing) r.held.push('광고비');
    r.net = r.held.length ? null : r.pre - r.ad;
    r.rate = r.net == null ? null : div(r.net, r.income);
    return r;
  }

  const roas = (sales, cost) => div(sales, cost);
  const breakeven = preRate => preRate > 0 ? 1 / preRate : null;                     // 0 이하면 광고 전부터 손실

  /* 하루 평균 판매. 재고 기록이 절반 넘게 있으면 팔 수 있던 날만, 아니면 수집이 끝난 모든 날로 나눕니다.
     sold = {날: 수량}, seen = {날: 재고}, end = 수집이 끝난 마지막 날, first = 자료 첫날 */
  function demand(sold, seen, end, n, first = -Infinity) {
    const D = []; for (let d = Math.max(first, end - n + 1); d <= end; d++) D.push(d);
    const known = D.filter(d => seen[d] != null), fixed = known.length > D.length / 2;      // 재고를 본 날이 적으면 팔린 날만 남아 평균이 부풀므로 보정하지 않습니다
    const use = fixed ? known.filter(d => sold[d] > 0 || seen[d] > 0) : D;
    return { v: use.length ? add(use, d => sold[d] || 0) / use.length : null, days: use.length, fixed };
  }
  const stockDays = (stock, v) => stock == null || !(v > 0) ? null : stock / v;      // 모르거나 안 팔리면 예측하지 않음

  /* 확정 입고를 날짜순으로 넣어 언제 비는지 계산합니다. inbound = [[며칠 뒤, 수량]]. end = 마지막 소진일(오늘부터 며칠 뒤) */
  function runway(stock, v, inbound = []) {
    if (stockDays(stock, v) == null) return null;
    let t = 0, left = stock; const gaps = [];
    for (const [d, q] of inbound.filter(x => x[1] > 0).map(x => [Math.max(0, x[0]), x[1]]).sort((a, b) => a[0] - b[0])) {
      const out = t + left / v;
      if (out < d) { gaps.push([out, d]); left = 0; } else left -= (d - t) * v;
      t = d; left += q;
    }
    return { end: t + left / v, gaps, first: gaps.length ? gaps[0][0] : t + left / v };
  }
  /* 권장 발주 = 하루 평균 × 목표 일수 − 재고 − 입고 예정. 남으면 0 */
  const reorder = (v, goal, stock, inbound = 0) => v > 0 ? Math.max(0, Math.ceil(v * goal - stock - inbound)) : 0;
  const deadline = (end, lead, safe) => end == null || lead == null || safe == null ? null : end - lead - safe;

  /* 이익이 왜 변했나. A, B = {상품: [수량, 매출, 정리본 판매가 합계, 원가, 수수료·물류]}. 단계 합계는 이익 차이와 같습니다. */
  function bridge(A, B) {
    const r = { vol: 0, price: 0, mix: 0, coupon: 0, cogs: 0, fee: 0 }, net = x => x[2] - x[3] - x[4], O = [0, 0, 0, 0, 0];
    let from = 0, to = 0;
    for (const k of new Set([...Object.keys(A), ...Object.keys(B)])) {
      const a = A[k] || O, b = B[k] || O;
      from += net(a); to += net(b);
      if (a[0] > 0 && b[0] > 0) { r.vol += (b[0] - a[0]) * a[1] / a[0]; r.price += b[1] - b[0] * a[1] / a[0]; } else r.mix += b[1] - a[1];
      r.coupon -= (b[1] - b[2]) - (a[1] - a[2]); r.cogs -= b[3] - a[3]; r.fee -= b[4] - a[4];
    }
    return { from, to, ...r };
  }

  /* 네 칸 나누기. x, y가 기준 이상이면 오른쪽, 위 */
  const quad = (x, y, mx, my) => (y >= my ? 't' : 'b') + (x >= mx ? 'r' : 'l');
  const median = a => { const s = [...a].sort((x, y) => x - y), n = s.length; return n ? (s[(n - 1) >> 1] + s[n >> 1]) / 2 : 0; };

  /* 큰 순서로 놓고 누적 비중을 붙입니다 */
  function pareto(rows, f) {
    const R = rows.filter(r => f(r) > 0).sort((a, b) => f(b) - f(a)), t = add(R, f); let c = 0;
    return R.map(r => { c += f(r); return { r, v: f(r), share: f(r) / t, cum: c / t }; });
  }

  /* 비교. 전기가 0이면 비율 대신 「신규」로 봅니다. */
  function change(cur, prev) {
    if (cur == null || prev == null) return null;
    return { abs: cur - prev, pct: prev ? (cur - prev) / Math.abs(prev) : null, fresh: !prev && !!cur };
  }

  /* 결제(또는 배송)한 뒤 win일이 모두 지난 묶음만 계산합니다. base = [[날, 수량]], back = [[날, 며칠 뒤, 수량]] */
  function cohort(base, back, from, to, asof, win = 14) {
    const sent = add(base.filter(r => r[0] >= from && r[0] <= to), r => r[1]);
    if (to + win > asof) return { sent, back: null, rate: null, kept: null, ready: false };
    const n = add(back.filter(r => r[0] >= from && r[0] <= to && r[1] <= win), r => r[2]);
    return { sent, back: n, rate: div(n, sent), kept: sent - n, ready: true };
  }

  /* 정산 차액. 입금을 적지 않은 회차는 null, 0원 입금은 0으로 계산합니다. */
  function payouts(due, paid) {
    return due.map(([k, d, a]) => { const x = paid.filter(p => p[0] === k && p[2] != null); return { k, d, due: a, real: x.length ? add(x, p => p[2]) : null, gap: x.length ? add(x, p => p[2]) - a : null }; });
  }

  /* 13주 자금. rows = [구분, 날, 금액, 상태, 지급회차, 정산에서 차감]. 정산에서 이미 빠진 비용은 다시 빼지 않습니다.
     mode '확정'이면 가정을 빼고 계산합니다. dow(날) = 월요일 0 */
  function cash(rows, due, dow, mode = '확정', n = 13) {
    const open = rows.filter(r => r[0] == '기초잔액').sort((a, b) => b[1] - a[1])[0], from = open ? open[1] : Math.min(...rows.map(r => r[1]), ...due.map(r => r[1]));
    if (!isFinite(from)) return null;
    const use = r => mode != '확정' || r[3] != '가정', skip = r => ['예', 'Y', 'y', 'O', 'o', '1'].includes(r[5]);
    const inn = rows.filter(r => r[0] == '입금' && use(r)), keys = new Set(inn.map(r => r[4]).filter(Boolean)), same = new Set(inn.map(r => r[1] + '|' + r[2]));
    const income = [...inn.map(r => [r[1], r[2]]), ...due.filter(d => !keys.has(d[0]) && !same.has(d[1] + '|' + d[2])).map(d => [d[1], d[2]])];
    const spend = rows.filter(r => !['기초잔액', '입금'].includes(r[0]) && use(r) && !skip(r)).map(r => [r[1], r[2]]);
    const start = from - dow(from), W = []; let bal = open ? open[2] : null;
    const last = Math.max(-Infinity, ...income.map(x => x[0]), ...spend.map(x => x[0]));
    for (let i = 0; i < n; i++) {
      const a = Math.max(from, start + i * 7), b = start + i * 7 + 6, pick = L => L.filter(x => x[0] >= a && x[0] <= b), I = pick(income), O = pick(spend);
      const inAmt = I.length ? add(I, x => x[1]) : null, outAmt = O.length ? add(O, x => x[1]) : null, filled = inAmt != null || outAmt != null;
      if (bal != null) bal += (inAmt || 0) - (outAmt || 0);
      W.push({ a, b, in: inAmt, out: outAmt, net: filled && income.length ? (inAmt || 0) - (outAmt || 0) : null, bal: open && income.length && a <= last ? bal : null, filled });
    }
    return { weeks: W, open: !!open, income: income.length > 0, low: W.filter(w => w.bal != null).sort((x, y) => x.bal - y.bal)[0] || null, skipped: rows.filter(r => use(r) && skip(r)).length };
  }

  /* 취소율. 옵션별 [주문 수, 취소를 뺀 수]. 주문이 10개보다 적으면 우연이 커서 전체 비율을 씁니다 */
  const cutRate = (rows, few = 10) => {
    const q = add(rows, r => r[1]), all = q ? Math.min(1, Math.max(0, 1 - add(rows, r => r[2]) / q)) : null;
    const own = new Map(rows.filter(r => r[1] >= few).map(r => [r[0], Math.min(1, Math.max(0, 1 - r[2] / r[1]))]));
    return { all, own, of: i => own.has(i) ? own.get(i) : all };
  };

  return { add, div, unit, pnl, roas, breakeven, demand, stockDays, runway, deadline, reorder, bridge, quad, median, pareto, cutRate, change, cohort, payouts, cash };
})();
if (typeof module != 'undefined') module.exports = K;
