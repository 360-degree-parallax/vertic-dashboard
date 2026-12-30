"""실행: python -m unittest discover -s tests   (모든 자료는 가상입니다)"""
import copy, datetime as dt, sys, unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / 'src'))
import book, business, vertic

T = lambda d, h=12: int(dt.datetime.combine(dt.date.fromisoformat(d), dt.time(h), vertic.KST).timestamp() * 1000)
order = lambda d, q=1, price=10000, o='11', h=12: [T(d, h), [[o, '가상 상품', q, price]]]


class Sheet(unittest.TestCase):
    def test_sheet_aliases(self):
        expected = {'판매 실적':'1', '광고 성과':'2'}
        old = {'판매원본':'1', '광고원본':'2'}
        self.assertEqual(book.source_tabs(old), expected)
        self.assertEqual(book.source_tabs({'판매원본':'1', '광고 성과':'2'}), expected)
        self.assertEqual(book.source_tabs({**expected, '판매원본':'3'}), expected)

    def test_two_sources_and_archived_cost(self):
        s = {'원가시트':'url','시트':{'원가':[1],'이름':{'2':'옛 상품'}}}
        data = {'판매 실적':[['옵션ID','옵션명'],['1','새 상품']], '광고 성과':[]}
        self.assertEqual(set(book.TABS),set(data))
        with mock.patch.object(book,'fetch',return_value=data), mock.patch.object(book,'months',return_value={'월':1}), mock.patch.object(book,'adverts',return_value=[1]):
            book.refresh_book(s,None)
        self.assertEqual(s['시트']['원가'],[1])
        self.assertEqual(s['시트']['이름'],{'1':'새 상품','2':'옛 상품'})
        self.assertEqual(s['시트']['광고'],[1])

    def test_발주번호에서_날짜를_읽는다(self):
        self.assertEqual(book.number_day('S-ABC260102'), '2026-01-02')
        self.assertEqual(book.number_day('CK-S-ABC-M2601032'), '2026-01-03')
        self.assertEqual(book.number_day('메모'), '')

    def test_월별은_엑셀_날짜와_줄_나뉨을_합친다(self):
        head = ['옵션 ID', '방문자', '장바구니', '주문', '총 매출(원)', '총 판매수', '총 취소 금액(원)', '총 취소된 상품수', '기준월']
        got = book.months([head, ['11', '100', '9', '5', '50,000', '5', '10,000', '-1', '46296'], ['11', '10', '1', '1', '10,000', '1', '0', '0', '2026-10']])
        self.assertEqual(got, {'2026-10': {'11': [60000, 6, 10000, 1, 110, 10, 6]}})

    def test_비슷한_상품이_둘이면_잇지_않는다(self):
        items = [('가상 컵 세트 화이트', 1), ('가상 컵 세트 블랙', 2)]
        self.assertEqual(book.match('가상 컵 세트 블랙', items), 2)
        self.assertIsNone(book.match('가상 컵 세트', items))
        self.assertIsNone(book.match('다른 물건', items))

    def test_열이_없으면_이전_값을_지킨다(self):
        with self.assertRaises(vertic.Stop):
            book.costs([['상품명', '가격'], ['가', '1']])
        s = {'원가시트': 'x', '시트': {'원가': [1]}}
        with mock.patch.object(book, 'fetch', side_effect=OSError), self.assertRaises(vertic.Stop):
            book.refresh_book(s, None)
        self.assertEqual(s['시트'], {'원가': [1]})

    def test_정리본에_없는_상품만_시트_원가로_채운다(self):
        s = {'시트': {'가정': [.1, 3000], '원가': [['브랜드 새 상품', '', 2000, '']]}}
        P = [['새 상품', '브랜드', None, 5, ''], ['옛 상품', '브랜드', [1, .1, 1, 9], 5, '연결'], ['모르는 것', '기타', None, 5, '']]
        business.fill(s, P, [[0, 0, 4, 40000, 4]], 0)
        self.assertEqual(P[0][2:5:2], [[2000, .1, 3000, 10000], '시트 원가'])
        self.assertEqual((P[1][2][0], P[2][2]), (1, None))


class Cost(unittest.TestCase):
    def test_위안화가_있으면_400을_곱한다(self):
        self.assertEqual(vertic.landed(' ¥ 19.5 ', 6825), 7800)
        self.assertEqual(vertic.landed('¥ 1,019.5', 1), 407800)
        self.assertEqual([vertic.landed(x, 750) for x in ('', '¥ 0', '3개 5위안')], [750] * 3)


class Cancel(unittest.TestCase):
    def test_두_화면의_취소율이_같다(self):
        import business
        page = (Path(vertic.__file__).parent / 'model.js').read_text()
        self.assertIn('CR=500/3500', page)
        self.assertEqual(business.CUT, 500 / 3500)


class Past(unittest.TestCase):
    def state(self):
        return {'원장': [[T('2026-09-24', 15), '11', 1, 10000, 1], [T('2026-09-25', 9), '11', 2, 20000, 1]], '상품명': {'11': '지금 이름'}}

    def test_앞에_붙이고_첫날은_온전한_값으로_바꾼다(self):
        s = self.state()
        vertic.refresh_past(s, {'지난': {'끝까지': '첫 판매', '판매': [order('2026-06-01'), order('2026-09-24', h=1), order('2026-09-24', h=15), order('2026-09-25', 9)]}})
        self.assertEqual([r[2] for r in s['원장']], [1, 1, 1, 2])       # 9월 25일은 가진 자료를 그대로 둡니다
        self.assertEqual((s['지난끝'], s['상품명']['11']), ('첫 판매', '지금 이름'))

    def test_빈_이름만_지난_주문에서_채운다(self):
        s = {'상품명': {'11': '지금 이름', '12': ''}}
        vertic.old_names(s, {'지난': {'판매': [order('2026-06-01'), order('2026-06-02', o='12'), order('2026-06-02', o='13')]}})
        self.assertEqual(s['상품명'], {'11': '지금 이름', '12': '가상 상품', '13': '가상 상품'})
        vertic.old_names(s, None)

    def test_가진_것보다_적으면_넣지_않는다(self):
        s = self.state(); was = copy.deepcopy(s)
        with self.assertRaises(vertic.Stop):
            vertic.refresh_past(s, {'지난': {'끝까지': '첫 판매', '판매': []}})
        self.assertEqual(s, was)

    def test_첫_판매보다_앞에서_멈춘다(self):
        asked = []
        def fetch(keys, a, b, keep=None):
            asked.append((a, b))
            return [order(b.isoformat())] if b > dt.date(2026, 7, 1) else []
        with mock.patch.object(vertic, 'fetch_orders', fetch):
            got = vertic.fetch_past({}, dt.date(2026, 9, 24))
        self.assertEqual((len(got['판매']), got['끝까지'], len(asked)), (4, '첫 판매', 7))
        self.assertTrue(all(x[0] == y[1] + dt.timedelta(days=1) for x, y in zip(asked, asked[1:])))

    def test_쿠팡이_옛_날짜를_거절하면_받은_데까지_쓴다(self):
        def fetch(keys, a, b, keep=None):
            if b < dt.date(2026, 9, 1):
                raise vertic.Stop('쿠팡 오류 HTTP 400')
            return [order(b.isoformat())]
        with mock.patch.object(vertic, 'fetch_orders', fetch):
            got = vertic.fetch_past({}, dt.date(2026, 9, 24))
        self.assertEqual((len(got['판매']), got['끝까지']), (1, '2026-08-27'))


if __name__ == '__main__':
    unittest.main()
