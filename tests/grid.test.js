// 실행: node --test tests/grid.test.js   (모든 숫자와 코드는 가상입니다)
const fs = require('fs'), path = require('path'), assert = require('assert'), test = require('node:test'), zlib = require('zlib');
const src = n => fs.readFileSync(path.join(__dirname, '../src', n), 'utf8'), eq = assert.strictEqual;
const G = new Function(`let M={base:Date.parse('2026-01-01T00:00:00+09:00')},S={per:'d7',sp:'',w:''},C='';const document={},won=v=>f(v)+'원',lc=()=>'red';${src('metrics.js')};${src('model.js')};${src('grid.js')};return{gsort,grid,xlsx,raw,LET,GX,crc32,mem,cwSet}`)();
const C = [{ k: 'n', h: '이름', t: 'tx', g: r => r.n }, { k: 'v', h: '금액', t: 'won', g: r => r.v, m: 'bar' }, { k: 'p', h: '비율', t: 'pc', g: r => r.p }, { k: 's', h: '그림', t: 'sp', s: () => '<svg></svg>' }, { k: 'id', h: '코드', t: 'id', g: r => r.id }];
const R = [{ n: '나', v: 1200.4, p: .1234, id: '00010000000001' }, { n: '가 <b>&', v: null, p: null, id: '' }, { n: '다', v: -300, p: -.05, id: '10000000002' }];

test('정렬: 빈 값은 어느 방향이든 아래에 둔다', () => {
  eq(G.gsort(C, R, ['v', 1]).map(r => r.v).join(), '-300,1200.4,'); eq(G.gsort(C, R, ['v', -1]).map(r => r.v).join(), '1200.4,-300,'); eq(G.gsort(C, R, ['n', 1])[0].n, '가 <b>&'); eq(G.gsort(C, R, ['없음', 1]), R);
});
test('열 이름은 엑셀과 같다', () => { eq(G.LET(0), 'A'); eq(G.LET(25), 'Z'); eq(G.LET(26), 'AA'); eq(G.LET(52), 'BA'); });
test('표: 이름의 특수문자를 막고, 저장할 줄은 화면과 같은 순서이며 그림 열은 뺀다', () => {
  const h = G.grid('x', { A: '이름', C, R, name: '가상', nm: r => ({ t: r.n }) }); assert(!h.includes('가 <b>&')); assert(h.includes('data-v="1200"')); assert(h.includes('data-v="0.1234"')); eq((h.match(/<tr class="">/g) || []).length, 3);
  const L = G.GX.x.rows(); eq(L[0].join(), '이름,이름,금액,비율,코드'); eq(JSON.stringify(L[1]), JSON.stringify(['나', '나', 1200, '12.3%', '00010000000001'])); eq(L[2][2], '');
});
test('엑셀 파일: zip 검사값이 맞고 숫자, 비율, 코드의 형식을 나눈다', async () => {
  const b = Buffer.from(await G.xlsx([['코드', '금액', '비율', '이름'], ['00010000000001', 1200, '12.3%', '<가상> & "품"'], ['2', -5.5, '-4.0%', '']], '가상').arrayBuffer()), F = {};
  let o = 0; while (b.readUInt32LE(o) === 0x04034b50) { const c = b.readUInt32LE(o + 14), n = b.readUInt32LE(o + 18), l = b.readUInt16LE(o + 26), name = b.toString('utf8', o + 30, o + 30 + l), d = b.subarray(o + 30 + l, o + 30 + l + n); eq(G.crc32(d), c); if (zlib.crc32) eq(zlib.crc32(d), c); F[name] = d.toString('utf8'); o += 30 + l + n; }
  eq(Object.keys(F).length, 6); eq(b.readUInt32LE(b.length - 6), o); const s = F['xl/worksheets/sheet1.xml'];
  assert(s.includes('<c r="A2" t="inlineStr"><is><t xml:space="preserve">00010000000001</t>')); assert(s.includes('<c r="B2" s="2"><v>1200</v>')); assert(s.includes('<c r="C2" s="3"><v>0.1230</v>')); assert(s.includes('<c r="B3" s="4"><v>-5.5</v>')); assert(s.includes('&lt;가상&gt; &amp; &quot;품&quot;')); assert(!s.includes('r="D3"')); assert(s.includes('autoFilter ref="A1:D3"'));
});
test('열 너비: 적어 둔 너비를 쓰고, 새로 생긴 열은 기본 너비로 둔다', () => {
  const o = { A: '이름', C, R, name: '가상', nm: r => ({ t: r.n }) }, box = {}; G.mem.get = k => box[k]; G.mem.set = (k, v) => { box[k] = v };
  assert(!G.grid('y', o).includes('g-cw')); G.cwSet('y', { '#': 44, nm: 200, v: 90, p: 5 }); const h = G.grid('y', o); assert(h.includes('gw g-cw'));
  eq([...h.matchAll(/<col data-k="(.*?)" style="width:(\d+)px"/g)].map(m => m[1] + m[2]).join(), '#44,nm200,n110,v90,p110,s110,id110'); assert(h.includes('<table style="width:774px">')); G.cwSet('y', null); assert(!G.grid('y', o).includes('g-cw'));
});
