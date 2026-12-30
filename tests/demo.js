// 가상 자료로 첫 화면을 만듭니다. 실행: node tests/demo.js 저장할파일.html   (모든 이름, 코드, 숫자는 가상입니다)
const fs = require('fs'), path = require('path'), src = n => fs.readFileSync(path.join(__dirname, '../src', n), 'utf8');
const DAY = 864e5, T = 120, base = Date.parse('2026-01-01T00:00:00+09:00'), at = new Date(base + T * DAY + 14.6 * 36e5), specs = [], L = [], sh = [];
let seed = 7; const rnd = () => (seed = seed * 16807 % 2147483647) / 2147483647;
const add = (pid, pn, on, per, stock, cost, x = {}) => { // per = 하루 판매, stock = 오늘 재고
  const i = specs.length, id = String(90000000001 + i), price = x.price || 10000, c = cost == null ? null : [cost, .108, 2200, price];
  specs.push({ c: '', l: pn, k: 'w', b: x.b || '가상상점', f: false, cost: c, raw: c, how: x.how || '정리본', id, pid, pn, on, sku: String(70000001 + i), gr: x.gr || 'NEW', nid: '', al: pn, oi: i });
  for (let d = x.from || 1; d <= T; d++) for (const [h, w] of [[9, .3], [13, .3], [20, .4]]) if (d < T || h < 15) { const q = Math.floor(per * w * (.6 + rnd() * .8) + rnd()); if (per && q) L.push([d * 24 + h, i, q, q * price, q]); }
  for (let d = T - 60; d <= T; d++) if (stock != null) sh.push([d, i, d === T ? stock : stock + Math.ceil(per) + 1]);
  return i;
};
const film = '10000000001', F = '가상 탈부착 노트북 화면 보호 필름 13인치 ~ 16인치 여러 규격';
add(film, F, '1개 15.6인치 (16:9)', 9, 420, 5200, { price: 26900 }); const b = add(film, F, '1개 16인치 (16:10)', 5, 18, 5600, { price: 27900 }); add(film, F, '1개 13.3인치 (16:9)', 1.4, 31, 4800, { price: 23900 }); add(film, F, '1개 16인치 (16:10)', .3, 4, 5600, { price: 19900, gr: '반품-상' });
const box = add('10000000002', '가상 접이식 투명 보관함', '3개 투명', 5, 40, 4100, { price: 16900 });
add('10000000003', '가상 접이식 투명 보관함', '1개 투명', 1, 90, 2600, { price: 8900 });       // 이름은 같고 등록상품 ID가 다릅니다
add('10000000004', '가상 벽걸이 유리 화병', '투명 19cm', 2, 0, 6900, { price: 11900 });
add('10000000005', '가상 인조 덩굴잎 장식', '그린 24개', 4, 55, 3600, { price: 13900 }); add('10000000006', '가상 우표 펀치 세트', '1세트', 1.5, 130, 5900, { price: 9900 });
add('10000000007', '가상 새 선물 봉투', '50매 꽃무늬', 3, 210, null, { price: 7900, from: T - 5 }); add('10000000008', '가상 사각 확대경', '카드형', 0, 85, 2400);
add('10000000009', '가상 여권 지갑', '블랙', 1, 0, 3100, { price: 12900 }); add('10000000009', '가상 여권 지갑', '네이비', .6, 44, 3100, { price: 12900 }); add('', '가상 코드 없는 상품', '', .5, 12, 2000, { how: '추정 원가' });
L.sort((x, y) => x[0] - y[0]);
const data = { now: +at, base, done: T - 1, files: [], L, sh, ads: [[T - 9, 0, '검색', 900, 80, 21000, 3, 80700, 3, 80700], [T - 9, b, '비검색', 400, 20, 9000, 0, 0, 1, 27900]], adlost: [[T - 9, 1500]], bill: Array.from({ length: 8 }, (_, k) => [T - 8 + k, 14000]).slice(0, 6), specs, part: [], desk: { po: [], paid: [], cash: [] }, eta: [[box, T + 3, 300]], soon: [], order: { 대기: [[7, '가상', 200, '', T - 9, true]] },
  set: { '전환 잠정기간': 14, '판단 최소 클릭수': 20, '판단 최소 광고비': 10000, '발주 소요일': 14, '안전재고': 14, '목표 재고': 56 }, good: { 판매: at.toISOString(), 재고: at.toISOString() }, adr: .03, promo: .07, month: Object.fromEntries(['01', '02', '03', '04'].map((k, n) => ['2026-' + k, { src: '주문', more: true, rows: specs.map((s, i) => [i, 0, 0, 0, 0, 300 + n * 90, 60, 20 + n * 5]) }])), fx: {}, real: {}, err: [], realDay: '' };
fs.writeFileSync(process.argv[2] || 'demo.html', src('one.html').replace('/*METRICS*/', src('metrics.js')).replace('/*MODEL*/', src('model.js')).replace('/*TABLE*/', src('table.js')).replace('/*GRID*/', src('grid.js')).replace('/*DATA*/null', JSON.stringify(data)));
