"""실행: python -m unittest discover -s tests   (모든 자료는 가상입니다)"""
import datetime as dt, sys, unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / 'src'))
import business
from vertic import KST


class Settled(unittest.TestCase):
    def setUp(self):
        self.base = int(dt.datetime(2026, 1, 1, tzinfo=KST).timestamp() * 1000)
        self.P = [['가', '', [5000, .1, 2000, 15000], 1, ''], ['나', '', [1000, .08, 3000, 9000], 1, ''], ['다', '', None, 1, '']]
        self.L = [[24 * 3, 0, 10, 160000, 9], [24 * 5, 1, 20, 170000, 20], [24 * 6, 2, 1, 10000, 1], [24 * 32, 0, 5, 70000, 5]]
        self.s = {'로켓': {'기준일': '2026-03-01', '정산': {'2026-01': [297000, 90000, 30000, 5000, 20000, 0, 100, 3000]}},
                  '시트': {'월별': {'2026-01': {'11': [160000, 10, 16000, 1, 0, 0, 0], '12': [170000, 20, 17000, 2, 0, 0, 0], '13': [10000, 1, 10000, 1, 0, 0, 0]}}}}

    def test_화면_마진_합계가_정산과_같다(self):
        real, fx = business.settled(self.s, self.P, self.L, self.base, {'11': 0, '12': 1, '13': 2})
        cost = 9 * 5000 + 18 * 1000
        self.assertEqual(real['2026-01'][8:], [cost, 0])
        fee, ship, rest = fx['2026-01']
        got = sum((a - a * (c[1] * fee + rest) - q * (c[2] * ship + c[0])) * (1 - business.CUT) for a, q, c in ((160000, 10, self.P[0][2]), (170000, 20, self.P[1][2])))
        self.assertAlmostEqual(got, 297000 - 90000 - 30000 - 5000 - 100 + 3000 - cost, places=4)      # 광고비 20,000원은 빼기 전

    def test_정산이_없으면_정리본을_그대로_쓴다(self):
        self.assertEqual(business.settled({}, self.P, self.L, self.base, {}), ({}, {}))
        self.assertEqual(business.current(self.P[0][2], {}, 9), self.P[0][2])
        self.assertIsNone(business.current(None, {'2026-01': [1, 1, 0]}, 9))
        self.assertEqual(business.current([5000, .11, 1100, 1], {'2026-01': [9, 9, 9], '2026-02': [1, 1, 0]}, 9), [5000, .11 / 1.1, 1100 / 1.1, 9])


if __name__ == '__main__':
    unittest.main()
