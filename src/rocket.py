"""비공개 저장소의 로켓그로스 분석 DB(analysis.sqlite)를 대시보드가 읽는 합계로 줄이고 잠급니다.
실행: DATA_KEY=... python src/rocket.py analysis.sqlite 기준일(2026-12-29)   →  rocket.enc
캠페인 이름, 접수별 줄, 상품명은 넣지 않습니다."""
import json
import os
import sqlite3
import sys
from pathlib import Path

COSTS = ('풀필먼트', '판매수수료', '쿠폰', '광고비', '밀크런', '라이브')


def reduce(path, day):
    db = sqlite3.connect(f'file:{path}?mode=ro', uri=True)
    n = lambda x: abs(round(float(x or 0)))
    month, pay, back = {}, {}, {}
    for m, o, *v in db.execute('select 월,"옵션 ID","총 매출(원)","총 판매수","총 취소 금액(원)","총 취소된 상품수",방문자,장바구니,주문 from monthly_options'):
        old = month.setdefault(m, {}).get(o, [0] * 7)
        month[m][o] = [a + n(b) for a, b in zip(old, v)]
    for m, sale, *v in db.execute(f"select 월,정산매출,{','.join(COSTS)},보상 from finance"):
        pay[m] = [n(sale), *map(n, v)]
    for d, o, kind, state in db.execute('select 접수일자,"옵션 ID",유형,처리상태 from returns'):
        v = back.setdefault(d[:7], {}).setdefault(o, [0, 0, 0])       # 환불, 그 밖(교환·배송중단), 폐기
        v[0 if kind == '환불' else 1] += 1
        v[2] += state == '폐기'
    return {'기준일': day, '월별': month, '정산': pay, '반품': back}


def join(s, got):
    """운영 시트에 이미 있는 달은 시트를 그대로 씁니다."""
    sheet = s.setdefault('시트', {})
    sheet['월별'] = {**got['월별'], **sheet.get('월별', {})}
    s['로켓'] = {k: got[k] for k in ('기준일', '정산', '반품')}


if __name__ == '__main__':
    import base64

    import build
    out = Path(__file__).resolve().parent.parent / 'rocket.enc'
    out.write_bytes(build.lock(base64.b64decode(os.environ['DATA_KEY']), json.dumps(reduce(sys.argv[1], sys.argv[2]), ensure_ascii=False).encode()))
    print(f'{out.name} {out.stat().st_size:,}바이트')
