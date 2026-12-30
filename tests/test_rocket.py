"""실행: python -m unittest discover -s tests   (모든 자료는 가상입니다)"""
import sqlite3, sys, tempfile, unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / 'src'))
import business
import rocket


class Rocket(unittest.TestCase):
    def test_합계만_남기고_시트의_달을_지킨다(self):
        with tempfile.TemporaryDirectory() as t:
            db = sqlite3.connect(Path(t) / 'a.sqlite')
            db.executescript('''create table monthly_options(월,"옵션 ID","총 매출(원)","총 판매수","총 취소 금액(원)","총 취소된 상품수",방문자,장바구니,주문);
            insert into monthly_options values('2026-01','11','20000','2','-10000','-1','9','3','2'),('2026-02','11','10000','1','0','0','5','1','1');
            create table finance(월,정산매출,비용,풀필먼트,판매수수료,쿠폰,광고비,밀크런,라이브,보상);
            insert into finance values('2026-01','10000','3000','1000','1000','500','400','60','40','200');
            create table returns(접수일자,유형,"옵션 ID",처리상태);
            insert into returns values('2026-01-05','환불','11','폐기'),('2026-01-06','교환','11','회수중');''')
            db.commit()
            db.close()
            got = rocket.reduce(Path(t) / 'a.sqlite', '2026-02-03')
        self.assertEqual(got['월별']['2026-01'], {'11': [20000, 2, 10000, 1, 9, 3, 2]})
        self.assertEqual(got['정산'], {'2026-01': [10000, 1000, 1000, 500, 400, 60, 40, 200]})
        self.assertEqual(got['반품'], {'2026-01': {'11': [1, 1, 1]}})
        s = {'시트': {'월별': {'2026-02': '시트 값'}}}
        rocket.join(s, got)
        self.assertEqual((s['시트']['월별']['2026-02'], sorted(s['시트']['월별'])), ('시트 값', ['2026-01', '2026-02']))


    def test_입고_예정과_날마다_광고비(self):
        db = sqlite3.connect(':memory:')
        db.executescript('''create table inbound("옵션 ID","입고일 (EDD)","입고요청수량","센터입고수량");
        insert into inbound values('11','20260105','40','0.0'),('11','20260105','60','0.0'),('12','20260105','10','10.0'),('13','20260101','50','0.0'),('14','20260106','10','4.0');
        create table ad_bill_raw("날짜","캠페인명","청구 가능 광고비");
        insert into ad_bill_raw values('전체',null,'300'),('2026년 01월 01일',null,'100'),(null,'가상 캠페인','100'),('2026년 01월 03일',null,'200');''')
        self.assertEqual(rocket.coming(db, '2026-01-04'), [['11', '2026-01-05', 100], ['14', '2026-01-06', 6]])
        self.assertEqual(rocket.bill(db), {'2026-01-01': 100, '2026-01-02': 0, '2026-01-03': 200})
        db.execute('create table campaign("월","캠페인","청구가능액")')
        db.executemany('insert into campaign values(?,?,?)', [('2025-12', '가상 캠페인', '500'), ('2025-12', '끝난 캠페인', '70')])
        link = {'연결': {'가상 캠페인': ['11', '12']}, '보고서끝': '2025-12-05', '보고서': {'가상 캠페인': 120, '끝난 캠페인': 71}}
        self.assertEqual(rocket.camps(db, link), [['가상 캠페인', ['11', '12'], '2026-01-01', '2026-01-01', 100], ['가상 캠페인', ['11', '12'], '2025-12-06', '2025-12-31', 380]])

    def test_캠페인_나누기(self):
        names, got = business.spread([['가', [1, 2], 5, 5, 90], ['가', [1, 2], 6, 6, 30], ['나', [3], 5, 6, 10], ['다', [], 5, 5, 7]], {(5, 1): 200, (6, 2): 100, (6, 3): 50})
        self.assertEqual(names, ['가', '나', '다'])
        self.assertEqual(got, [[5, 1, 60, 0], [5, 2, 30, 0], [6, 1, 20, 0], [6, 2, 10, 0], [6, 3, 10, 1], [5, None, 7, 2]])

    def test_낱개_발주를_세트로(self):
        self.assertEqual(rocket.sets('가상 고데기 정리함 거치대, 3개, 투명', 1800, False), (600, True))
        self.assertEqual(rocket.sets('가상 모종트레이, 5개', 250, False), (50, True))
        self.assertEqual(rocket.sets('가상 고데기 정리함, 4개', 240, False), (240, False))
        self.assertEqual(rocket.sets('가상 필름', 10, True), (10, True))
        self.assertEqual(rocket.sets('가상 발매트, 토마토', 100, False), (100, True))
        self.assertEqual(rocket.sets('가상 발매트, 그레이', 100, False), (100, False))

    def test_발주와_보관_기간(self):
        db = sqlite3.connect(':memory:')
        cols = ','.join(f'"보관기간별 판매가능재고 (전일자 기준) {x}"' for x in ('1~30일', '31~45일', '46~60일', '61~120일', '121~180일', '181일+'))
        db.executescript(f'''create table stock("옵션 ID",{cols});insert into stock values('11','5','1','2','3','4','0'),('12','0','0','0','0','0','0');
        create table sellout(option_id,product,grade,qty,cn_sku,match_type,price,unit_cost);
        insert into sellout values('11','가상 가','NEW',5,'S1','규격후보',9000,3000),('13','가상 가','반품-상',1,'S1','규격후보',8000,3000),('12','가상 나','NEW',0,'S2','수동후보',null,null),('14','가상 별모양 실링왁스 비즈 24색','NEW',0,null,'미연결',null,null),('15','가상 별모양 실링왁스','반품-상',1,'S3','수동후보',900,300);
        create table cn_orders(po,ordered_on,status,total_fen);insert into cn_orders values('비밀1','2026-01-01','부분입고',10050),('비밀2','2026-01-02','캔슬',99),('비밀3','2025-12-01','출고완료',5000);
        create table cn_lines(po,sku,item,qty);insert into cn_lines values('비밀1','S0','가상 가',30),('비밀1','S1','가상 가',10),('비밀1','S2','가상 나',7),('비밀3','S1','가상 가',99),('비밀1','S3','가상 별모양 실링왁스 24색',5);
        create table cn_alias(sku,canonical);insert into cn_alias values('S0','S1'),('S1','S1'),('S2','S2'),('S3','S3');''')
        got = rocket.stock(db)
        self.assertEqual(got['보관'], {'11': [5, 3, 7]})
        self.assertEqual(got['추정원가']['11'], [3000, 9000])
        self.assertEqual(got['발주'], {'위안': 150.5, '건수': 2, '대기': [['11', '가상 가', 40, '부분입고', '2026-01-01', True], ['12', '가상 나', 7, '부분입고', '2026-01-01', False], ['14', '가상 별모양 실링왁스 24색', 5, '부분입고', '2026-01-01', True]]})
        self.assertNotIn('비밀', str(got))


if __name__ == '__main__':
    unittest.main()
