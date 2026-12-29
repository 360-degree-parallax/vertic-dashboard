"""실행: python -m unittest discover -s tests   (모든 자료는 가상입니다)"""
import copy, json, sys, tempfile, unittest, zipfile
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / 'src'))
import datetime as dt
import files, vertic

BASE = ['날짜', '광고집행 옵션ID', '광고 노출 지면', '광고전환매출발생 옵션ID', '노출수', '클릭수', '광고비', '총 판매수량(1일)', '총 전환매출액(1일)', '총 판매수량(14일)', '총 전환매출액(14일)']
line = lambda d, cost, where='검색 영역', o='11', *more: [d, o, where, o, '100', '10', str(cost), '1', '9000', '2', '18000', *more]


def state():
    return {'옵션': {'11': 'X-1'}, '상품명': {'11': '가상 필름'}, '사업': {'브랜드': {}}, '광고': [], '광고전체': []}


class Files(unittest.TestCase):
    def setUp(self):
        t = tempfile.TemporaryDirectory()
        self.addCleanup(t.cleanup)
        self.root = Path(t.name)
        files.prepare(self.root)

    def put(self, name, rows, enc='utf-8-sig'):
        (self.root / name).write_text('\r\n'.join(','.join(r) for r in rows), encoding=enc)

    def run_scan(self, s, **k):
        f = s.get('파일', {})
        b = files.scan(self.root, [[r['표시'], r['버전']] for r in f.get('보고서', [])] + f.get('지난표시', []), **k)
        files.merge(s, json.loads(json.dumps(b)))
        return b

    def cost(self, s):
        return sum(r[6] for r in s['광고'])

    def test_같은_파일은_한_번만(self):
        s = state()
        self.put('광고/a.csv', [BASE, line('20261201', 500), line('20261202', 700)])
        self.run_scan(s)
        self.put('광고/b.csv', [BASE, line('20261201', 500), line('20261202', 700)])       # 이름만 다른 사본
        self.assertEqual(self.run_scan(s)['보고서'], [])
        self.assertEqual(self.cost(s), 1200)
        self.assertEqual(sum(r[2] for r in s['광고전체']), 1200)

    def test_수정본은_더하지_않고_바꿈(self):
        s = state()
        self.put('광고/a.csv', [BASE, line('20261201', 500), line('20261202', 700)])
        self.run_scan(s)
        self.put('광고/b.csv', [BASE, line('20261202', 710), line('20261203', 100)], 'cp949')
        self.run_scan(s)
        self.assertEqual(self.cost(s), 1310)
        self.put('광고/c.csv', [BASE, line('20261201', 10), line('20261202', 10)])          # 일부 캠페인만 담긴 파일
        self.run_scan(s)
        self.assertEqual(self.cost(s), 1310)
        self.assertEqual(s['파일']['결과'][0][3], '검토 필요')

    def test_검색어_열이_없음_비어_있음_있음(self):
        a = files.ads([BASE, line('20261201', 500)])['키워드']
        self.assertEqual(a['상태'], '열 없음')
        b = files.ads([BASE + ['키워드'], line('20261201', 500, '검색 영역', '11', '-')])['키워드']
        self.assertEqual((b['상태'], b['검색 줄'], b['값 있는 줄']), ('값 비어 있음', 1, 0))
        c = files.ads([BASE + ['키워드'], line('20261201', 500, '검색 영역', '11', '가상어'), line('20261201', 200, '검색 영역', '11', ''), line('20261201', 90, '비검색 영역', '11', '-')])['키워드']
        self.assertEqual({(r[0], r[1]): r[4] for r in c['줄']}, {('검색', '가상어'): 500, ('검색', ''): 200, ('비검색', ''): 90})

    def test_비용_열이_없는_키워드_보고서(self):
        r = files.ads([['키워드', '노출수', '클릭수', '총 판매수량'], ['가상어', '100', '9', '1']], '20261201_20261231.csv')
        self.assertEqual((r['단위'], r['기간'], r['키워드']['비용 열']), ('기간 합계', ['2026-12-01', '2026-12-31'], False))
        self.assertIsNone(r['키워드']['줄'][0][4])
        self.assertNotIn('줄', r)
        with self.assertRaises(files.Bad):
            files.ads([['키워드', '클릭수'], ['가상어', '9']], '기간없음.csv')
        with self.assertRaisesRegex(files.Bad, '광고비'):
            files.ads([[c for c in BASE if c != '광고비'], ['20261201'] * 10])

    def test_읽는_방법이_바뀌면_검색어만_다시(self):
        s = state()
        self.put('광고/a.csv', [BASE + ['키워드'], line('20261201', 500, '검색 영역', '11', '가상어')])
        self.run_scan(s)
        s['파일']['보고서'][0].update(버전=0, 키워드={'상태': '열 없음', '줄': []})
        before = copy.deepcopy((s['광고'], s['광고전체']))
        self.run_scan(s)
        self.assertEqual((s['광고'], s['광고전체']), before)
        self.assertEqual(s['파일']['보고서'][0]['키워드']['상태'], '있음')

    def test_깨진_파일은_기존_자료를_지킴(self):
        s = state()
        self.put('광고/a.csv', [BASE, line('20261201', 500)])
        self.run_scan(s)
        (self.root / '광고/x.xlsx').write_bytes(b'nope')
        (self.root / '광고/y.pdf').write_bytes(b'nope')
        b = self.run_scan(s)
        self.assertEqual(len(b['결과']), 2)
        self.assertEqual(self.cost(s), 500)

    def test_부분반품_교환_진행중_중복(self):
        h = ['반품일', '반품수량', '반품사유', '옵션ID', '주문번호', '확정일', '유형', '반품상태', '반품접수번호']
        rows = [h, ['2026-12-10', '1', '가상 사유', '11', 'A1', '2026-12-10', '반품', '완료', 'r1'], ['2026-12-10', '1', '가상 사유', '11', 'A1', '2026-12-10', '반품', '완료', 'r1'],
                ['2026-12-11', '2', '가상 사유', '11', 'B1', '2026-12-11', '교환', '완료', 'r2'], ['2026-12-11', '1', '가상 사유', '11', 'C1', '', '반품', '접수', 'r3'], ['2026-12-12', '1', '다른 사유', '11', 'Z9', '2026-12-12', '반품', '완료', 'r4']]
        book = {files.hide('k', 'A1', '11'): ['2026-12-01', 3]}         # 3개 가운데 1개만 반품
        self.put('반품/a.csv', rows)
        b = files.scan(self.root, key='k', orders=book)
        r = b['보고서'][0]
        self.assertEqual(sum(x[3] for x in r['줄']), 2)
        self.assertEqual(r['연결'], [['2026-12-01', '11', 9, -1, '', 1]])
        self.assertEqual(r['따로'], {'교환': 2, '진행 중': 1, '원주문 미연결': 1})
        self.assertNotRegex(json.dumps(b), 'A1|Z9|r1')                  # 주문번호와 접수번호가 밖으로 나가지 않음

    def test_반품_수량_열이_없으면_건수(self):
        r = files.returns([['반품일'], ['2026-12-10'], ['2026-12-10']])
        self.assertEqual((r['단위'], r['줄'][0][3], r['연결']), ('건수', 2, []))

    def test_겹치는_정산은_검토(self):
        s, h = state(), ['지급회차', '지급예정일', '확정지급액']
        self.put('정산/a.csv', [h, ['1회', '2026-12-01', '100'], ['2회', '2026-12-08', '100']])
        self.run_scan(s)
        self.put('정산/b.csv', [h, ['2회', '2026-12-08', '100'], ['3회', '2026-12-15', '100']])
        self.run_scan(s)
        self.assertEqual(len(s['파일']['보고서']), 1)
        self.assertEqual(s['파일']['결과'][0][3], '검토 필요')
        self.put('정산/c.csv', [h, ['1회', '2026-12-01', '100'], ['2회', '2026-12-08', '100'], ['3회', '2026-12-15', '100']])
        self.run_scan(s)
        self.assertEqual([x[0] for x in s['파일']['보고서'][0]['줄']], ['1회', '2회', '3회'])

    def test_입력표_빈칸과_0(self):
        self.put('정산/입금표.csv', [['지급회차', '입금일', '입금액'], ['1회', '2026-12-01', '0'], ['2회', '', '']])
        self.assertEqual(files.scan(self.root)['표']['정산/입금표.csv'], [['1회', '2026-12-01', 0], ['2회', None, None]])
        self.put('자금/자금표.csv', [files.TABLES['자금/자금표.csv'], ['월세', '2026-12-01', '100', '', '', '']])
        b = files.scan(self.root)
        self.assertNotIn('자금/자금표.csv', b['표'])
        self.assertIn('구분', b['결과'][0][3])

    def test_발주표_날짜와_빈칸(self):
        self.put('발주/발주표.csv', [files.TABLES['발주/발주표.csv'], ['X-1', '2026-12-01', '300', '2026. 12. 20', '', '확정', '14', '', '']])
        self.assertEqual(files.scan(self.root)['표']['발주/발주표.csv'], [['X-1', '2026-12-01', 300, '2026-12-20', None, '확정', 14, None, '']])


class Api(unittest.TestCase):
    def test_재고_0과_응답_누락(self):
        rows = [{'vendorItemId': 1, 'inventoryDetails': {'totalOrderableQuantity': 0}}, {'vendorItemId': 2, 'inventoryDetails': {}}, {'vendorItemId': 3}, {'vendorItemId': 4, 'inventoryDetails': {'totalOrderableQuantity': 7}, 'salesCountMap': {'SALES_COUNT_LAST_THIRTY_DAYS': 5}}]
        with mock.patch.object(vertic, 'pages', return_value=rows):
            self.assertEqual(vertic.fetch_stock({}), {'1': [0, 0], '4': [7, 5]})

    def test_수집_실패면_마지막_성공_시각이_남음(self):
        s = {'판매': [['2026-12-01', 1, 1, 1]], '판매기준일': '2026-12-01', '성공': {'재고': '옛 시각'}, '수집': ''}
        box = {'at': dt.datetime(2026, 12, 2, tzinfo=vertic.KST), '판매': None, '재고': None, '오류': {'판매': 'x', '재고': 'y'}}
        with mock.patch.object(vertic, 'refresh_cost'), mock.patch.object(vertic, 'refresh_ads'):
            s = vertic.refresh(s, '.', box)
        self.assertEqual(s['성공'], {'재고': '옛 시각'})
        self.assertIn('쿠팡 재고 수집 확인', s['오류'])

    def test_정산_진단은_건수만_남기고_계좌를_버림(self):
        def call(keys, path, params, any_list=False):
            if 'revenue-history' in path:
                self.assertLessEqual(vertic.D(params['recognitionDateTo']) - vertic.D(params['recognitionDateFrom']), dt.timedelta(days=30))
                return {'data': [{'orderId': 1 if not params['token'] else 2, 'recognitionDate': '2026-10-05'}], 'hasNext': not params['token'], 'nextToken': 'n'}
            self.assertEqual(params, {'revenueRecognitionYearMonth': '2026-10'})
            return {'data': [{'settlementDate': '2026-11-20', 'revenueRecognitionYearMonth': '2026-10', 'finalAmount': 100, 'status': 'DONE', 'bankAccount': '비밀', 'bankAccountHolder': '비밀'}]}
        with mock.patch.object(vertic, 'call', call), mock.patch.object(vertic, 'GAP', 0):
            r = vertic.settlement_check({'vendor': 'v'}, '2026-10', lambda o: o == 2)
        self.assertEqual(r['매출내역'], {'응답': '정상', '끝까지 받음': True, '원본': 2, '필터 후': 2, '로켓그로스 일치': 1})
        self.assertEqual(r['지급내역']['지급'], [['지급 완료', '2026-11-20', 100]])
        self.assertNotIn('비밀', json.dumps(r, ensure_ascii=False))


if __name__ == '__main__':
    unittest.main()
