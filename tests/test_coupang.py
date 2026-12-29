"""실행: python -m unittest discover -s tests   (모든 자료는 가상입니다)"""
import datetime as dt, json, sys, unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / 'src'))
import coupang, vertic

KEYS = {'vendor': 'A00TEST', 'access': 'a', 'secret': 's'}
DAY = vertic.now().date()


class Coupang(unittest.TestCase):
    def setUp(self):
        self.log, self.fail = [], ()
        for p in (mock.patch.object(coupang, 'call', self.call), mock.patch.object(coupang, 'GAP', 0)):
            p.start()
            self.addCleanup(p.stop)

    def call(self, keys, path, params, any_list=False, shape='list'):
        self.log.append(path)
        if any(f in path for f in self.fail):
            raise vertic.Stop('쿠팡이 요청을 거절했습니다(HTTP 403). 비밀 내용')
        if path.endswith('/seller-products'):
            return {'data': [{'sellerProductId': 1, 'statusName': '승인완료'}, {'sellerProductId': 2, 'statusName': '상품삭제'}], 'nextToken': ''}
        if path.endswith('/seller-products/1'):
            return {'data': {'items': [
                {'rocketGrowthItemData': {'vendorItemId': 11, 'priceData': {'originalPrice': 20000, 'salePrice': 15000}}, 'marketplaceItemData': {'vendorItemId': 12, 'priceData': {'salePrice': 9}}},
                {'marketplaceItemData': {'vendorItemId': 13, 'priceData': {'salePrice': 9}}},
                {'vendorItemId': 14, 'originalPrice': 0, 'salePrice': 7000}]}}
        if path.endswith('/inventories'):
            return {'data': {'onSale': False, 'salePrice': 15000}}
        if path.endswith('/items'):
            return {'data': {'content': [{'vendorItemId': 11}] if params['page'] == 0 else []}}
        if path.endswith('/coupons'):
            return {'data': {'content': [{'couponId': 5, 'promotionName': '가상', 'type': 'RATE', 'discount': 10, 'maxDiscountPrice': 1000, 'endAt': '2027-01-31 23:59:00'}] if params['page'] == 1 else []}}
        if 'settlement' in path:
            return {'data': [{'settlementType': 'MONTHLY', 'totalSale': 100, 'finalAmount': 80, 'status': 'DONE', 'bankAccount': '비밀계좌', 'bankAccountHolder': '비밀이름'}]}
        if path.endswith('/onlineInquiries'):
            first = params['pageNum'] == 1 and params['inquiryEndAt'] == DAY.isoformat()
            return {'data': {'content': [{'inquiryId': 1, 'vendorItemId': 11, 'inquiryAt': f'{DAY} 10:00:00', 'content': '비밀문의 15.6인치 맞나요', 'orderIds': [99], 'commentDtoList': []}] if first else []}}
        return {'data': {'content': []}}

    def state(self, **k):
        return {'원장': [[int(dt.datetime.combine(DAY, dt.time(), vertic.KST).timestamp() * 1000), '11', 1, 1, 1]], **k}

    def test_로켓그로스_옵션의_판매가만_받는다(self):
        self.assertEqual(coupang.prices(KEYS, {'11': [3, 0], '14': [0, 0]}), {'11': [20000, 15000, False], '14': [0, 7000, None]})

    def test_본문과_계좌는_나가지_않는다(self):
        got = coupang.collect(KEYS, self.state(), {'11': [3, 0]})
        self.assertEqual(got['오류'], {})
        self.assertEqual(got['문의']['줄'], [[DAY.isoformat(), '11', False, '규격·호환', '상품문의']])
        text = json.dumps(got, ensure_ascii=False)
        self.assertNotIn('비밀', text)
        self.assertNotIn('99', text.replace('1999', ''))

    def test_하나가_막혀도_나머지는_받고_지난_값을_지킨다(self):
        s = self.state(더={'쿠폰': {'때': '2026-01-01T00:00', '줄': ['지난 값']}})
        self.fail = ('/coupons',)
        got = coupang.collect(KEYS, s, {})
        self.assertEqual(got['오류'], {'쿠폰': '쿠팡이 답하지 않았습니다(HTTP 403).'})
        coupang.merge(s, got, vertic.now().isoformat())
        self.assertEqual(s['더']['쿠폰']['줄'], ['지난 값'])
        self.assertIn('11', s['더']['판매가']['줄'])
        self.log.clear()
        again = coupang.collect(KEYS, s, {})        # 같은 날에는 문의만 다시 묻습니다
        self.assertTrue(all('nquiries' in p for p in self.log))
        self.assertEqual(set(again), {'오류', '문의'})

    def test_지급이_끝난_옛_달은_다시_묻지_않는다(self):
        first = (DAY - dt.timedelta(days=200)).replace(day=1)
        old = {f'{first:%Y-%m}': [['MONTHLY', '', '', '', 1, 0, 0, 0, 1, True]]}
        self.assertNotIn(f'{first:%Y-%m}', coupang.payouts(KEYS, first, old))
        old[f'{first:%Y-%m}'][0][9] = False
        self.assertIn(f'{first:%Y-%m}', coupang.payouts(KEYS, first, old))

    def test_쿠폰을_뺀_값(self):
        self.assertEqual([coupang.after(15000, ['', *c]) for c in (('RATE', 10, 1000), ('RATE', 10, 0), ('PRICE', 2000, 0), ('NEW', 1, 0))], [14000, 13500, 13000, None])


if __name__ == '__main__':
    unittest.main()
