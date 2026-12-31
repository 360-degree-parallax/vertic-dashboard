import csv,os,tempfile,unittest,sys
import datetime as dt
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'src'))
from incoming import reconcile,project,folder,HAND,HEAD


class Inbound(unittest.TestCase):
    def setUp(self):
        self.data=dict(day='2026-01-01',cnTotal=3,wingTotal=2,
            cn=[dict(id='a',name='신규',active=True,ordered=21,shipped=9,excluded=3,pack=3),
                dict(id='b',active=False)],
            wing=[dict(id='c',name='가',active=True,requested=3,received=1,cancelled=0,pack=1,option='11')])

    def test_remaining(self):
        r=project(reconcile(self.data),{'11':0},str)
        self.assertEqual(r['cn'],[[None,'신규',3,None]])
        self.assertEqual(r['wing'],[[0,'가',2,None]])

    def test_multiple_or_invalid(self):
        for field,value in [('ordered',22),('shipped',24),('active',False),('pack',0)]:
            with self.assertRaises(ValueError):
                reconcile(dict(self.data,cn=[dict(self.data['cn'][0],**{field:value})]))
        with self.assertRaises(ValueError):
            reconcile(dict(self.data,wing=self.data['wing']*2,wingTotal=4))


WING = ['등록상품 ID', '옵션 ID', 'SKU ID', '등록상품명，옵션명', '입고요청 ID', '입고일 (EDD)', '입고요청수량', '센터입고수량', '진열완료수량', '물류센터 (FC)', '상품등록일']
KST = dt.timezone(dt.timedelta(hours=9))
DAY = dt.date(2026, 3, 10)


class Folder(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        folder(self.root, DAY)

    def tearDown(self):
        self.tmp.cleanup()

    def put(self, name, rows, day=DAY, hour=9):
        p = self.root / '입고' / name
        with open(p, 'w', newline='', encoding='utf-8-sig') as f:
            csv.writer(f).writerows(rows)
        at = dt.datetime.combine(day, dt.time(hour), KST).timestamp()
        os.utime(p, (at, at))

    def wing(self, *rows):
        return [WING] + [['1', o, 's', '가상, ' + o, req, eta, want, got, got, 'FC', ''] for o, req, eta, want, got in rows]

    def test_empty_template_is_not_zero(self):
        self.assertEqual(folder(self.root, DAY), (None, []))

    def test_wing(self):
        self.put('a.csv', self.wing(('11', 'r1', '20260312', 50, 0), ('11', 'r2', '20260301', 100, 99), ('12', 'r3', '20260301', 40, 10), ('13', 'r4', '20260101', 30, 0)))
        got, note = folder(self.root, DAY)
        self.assertEqual(got['wing'], [['11', '가상, 11', 50, '2026-03-12'], ['12', '가상, 12', 30, '2026-03-01']])
        self.assertEqual(got['at'], {'wing': '2026-03-10'})
        self.assertIn('30개', note[0][1])

    def test_newest_day_and_same_request_once(self):
        self.put('old.csv', self.wing(('99', 'r0', '20260312', 500, 0)), DAY - dt.timedelta(1))
        self.put('b.csv', self.wing(('11', 'r1', '20260312', 50, 0), ('12', 'r2', '20260312', 7, 0)))
        self.put('a.csv', self.wing(('11', 'r1', '20260312', 50, 50)), hour=10)
        self.assertEqual([r[:3:2] for r in folder(self.root, DAY)[0]['wing']], [['12', 7]])

    def test_cn_table_and_unknown_file(self):
        self.put(HAND, [HEAD, ['p1', '가상 상품', '', '90', '30', '0', '3', ''], ['p1', '취소 상품', '', '90', '0', '0', '', '캔슬'], ['p2', '가상 고데기 정리함, 3개', '', '30', '0', '', '', '']])
        self.put('x.csv', [['상품명', '주문수량'], ['가', '1']])
        got, note = folder(self.root, DAY)
        self.assertEqual(got['cn'], [['', '가상 상품', 20, None], ['', '가상 고데기 정리함, 3개', 10, None]])
        self.assertIn('발주번호, 출고수량', note[0][1])

    def test_arrivals_overlap_and_names(self):
        ms = lambda d: int(dt.datetime(2026, 3, d, 12, tzinfo=KST).timestamp() * 1000)
        snap = {'day': '2026-03-10', 'at': {'wing': '2026-03-10', 'cn': '2026-03-10'}, 'wing': [['11', '가', 50, '2026-03-11'], ['12', '나', 30, '2026-03-15']],
                'cn': [['', '나, 1개', 100, None], ['', '모르는 상품', 5, None]]}
        s = {'재고기록': {'2026-03-10': {'11': [10], '12': [3]}, '2026-03-11': {'11': [38], '12': [4]}}, '원장': [[ms(11), '11', 2, 1000]], '상품명': {'12': '나 1개'}}
        r = project(snap, {'11': 0, '12': 1}, str, s)
        self.assertEqual(r['wing'], [[0, '가', 20, '2026-03-11'], [1, '나', 30, '2026-03-15']])      # 28개 늘고 2개 팔렸으니 30개 입고
        self.assertEqual(r['cn'], [[1, '나, 1개', 70, None], [None, '모르는 상품', 5, None]])       # 쿠팡에 이미 접수한 30개는 한 번만
