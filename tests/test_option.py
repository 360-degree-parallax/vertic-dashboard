"""실행: python -m unittest discover -s tests   (모든 자료는 가상입니다)"""
import sqlite3, sys, unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / 'src'))
import business
import rocket


class Option(unittest.TestCase):
    def test_재고_표를_먼저_쓰고_없는_옵션만_채운다(self):
        db = sqlite3.connect(':memory:')
        db.executescript('''create table stock("옵션 ID","등록상품 ID","SKU ID","등록상품명","옵션명","상품등급");
        insert into stock values('11','100','901','가상 보관함','1개 투명','NEW'),(12,100.0,'902','가상 보관함','1개 투명','반품-상');
        create table options("옵션 ID","옵션명","상품명","등록상품ID");
        insert into options values('11','다른 이름','다른 이름','999'),('13','가상 우산, 1개, 검정','가상 우산','200');
        create table stats30("옵션ID","노출상품ID");
        insert into stats30 values('11','7001'),('99','7009');''')
        self.assertEqual(rocket.catalog(db, ['stock', 'options', 'stats30']), {
            '11': ['100', '가상 보관함', '1개 투명', '901', 'NEW', '7001'], '12': ['100', '가상 보관함', '1개 투명', '902', '반품-상', ''],
            '13': ['200', '가상 우산', '1개, 검정', '', '', '']})

    def test_표가_없으면_비운다(self):
        self.assertEqual(rocket.catalog(sqlite3.connect(':memory:'), []), {})

    def test_합친_칸을_옵션으로_나눠도_원가와_재고가_같다(self):
        s = {'사업': {'브랜드': {}}, '상품명': {'11': '가상 보관함', '12': '가상 보관함'}, '재고기록': {'2026-01-02': {'11': [3, 0], '12': [4, 0]}},
             '로켓': {'상품표': {'11': ['100', '가상 보관함', '투명', '901', 'NEW', ''], '14': ['300', '가상 새 상품', '흰색', '904', 'NEW', '']}, '입고예정': [['11', '2026-01-05', 5], ['14', '2026-01-06', 9]]}}
        P = [['보관함', '가상', [4000, .1, 2000, 9000], 7, '이름']]
        rows, at, film, lines = business.by_option(s, {'11': 0, '12': 0}, {0: 0}, {'12': 0}, P, sorted(s['재고기록'].items()))
        self.assertEqual(at, {'11': 0, '12': 1, '14': 2})          # 오는 중이기만 한 옵션도 빠지지 않습니다
        self.assertEqual([r[2] for r in rows], [P[0][2], P[0][2], None])
        self.assertEqual([r[3] for r in rows], [3, 4, None])
        self.assertEqual(sum(q for _, _, q in lines), P[0][3])
        self.assertEqual(film, {1: 0})


if __name__ == '__main__':
    unittest.main()
