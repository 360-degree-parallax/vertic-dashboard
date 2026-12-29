"""실행: python -m unittest discover -s tests   (모든 자료는 가상입니다)"""
import sqlite3, sys, tempfile, unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / 'src'))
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


if __name__ == '__main__':
    unittest.main()
