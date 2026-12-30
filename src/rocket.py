"""비공개 저장소의 로켓그로스 분석 DB(analysis.sqlite)를 대시보드가 읽는 합계로 줄이고 잠급니다.
실행: DATA_KEY=... python src/rocket.py analysis.sqlite 기준일(2026-12-29) [캠페인.json]   →  rocket.enc
캠페인.json은 {"연결": {캠페인 이름: [옵션 ID]}, "보고서끝": 날짜, "보고서": {캠페인 이름: 그달 보고서에 있던 광고비}}입니다.
접수별 줄은 넣지 않습니다. 등록상품·옵션·SKU 코드와 캠페인 이름은 잠근 파일 안에만 둡니다."""
import datetime as dt
import json
import os
import re
import sqlite3
import sys
from pathlib import Path

COSTS = ('풀필먼트', '판매수수료', '쿠폰', '광고비', '밀크런', '라이브')


def reduce(path, day, link=None):
    from contextlib import closing
    with closing(sqlite3.connect(Path(path).resolve().as_uri() + '?mode=ro', uri=True)) as db:
        return _reduce(db, day, link)


def _reduce(db, day, link):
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
    out = {'기준일': day, '월별': month, '정산': pay, '반품': back}
    tables = {r[0] for r in db.execute("select name from sqlite_master")}
    if 'sellout' in tables:
        out.update(stock(db))
    book = catalog(db, tables)
    if book:
        out['상품표'] = book
    if 'inbound' in tables:
        out['입고예정'] = coming(db, day)
    if 'ad_bill_raw' in tables:
        out['광고일'] = bill(db)
        if link:
            out['광고캠페인'] = camps(db, link)
    return out


# 사람이 확인한 발주와 상품 연결. (이름, 함께 있어야 할 말, 한 세트 개수, 확인 여부). 중국에서 낱개로 사는 상품은 세트 개수로 나눕니다
SETS = (('고데기 정리함', '3개', 3, True), ('모종트레이', '5개', 5, True), ('담쟁이', '24개', 1, True),
        ('뜨개 꽃 화분', '해바라기', 1, True), ('발매트', '토마토', 1, True), ('아일렛', '6mm', 1, True), ('별모양 실링왁스', '24색', 1, True))
# 후보가 반품 옵션을 가리켜 지금 파는 옵션으로 바꿀 상품. (발주 이름, 판매 상품 이름)
OWNER = (('별모양 실링왁스', '별모양 실링왁스 비즈'),)


def sets(item, q, ok):
    for name, mark, size, checked in SETS:
        if name in item and mark in item:
            return q // size, ok or checked
    return q, ok


def catalog(db, tables):
    """{옵션 ID: [등록상품 ID, 등록상품명, 옵션명, SKU ID, 등급, 노출상품 ID]}. 코드는 모두 글자이고, 이름은 쿠팡 원문 그대로입니다.
    재고 표를 먼저 쓰고, 없는 옵션만 판매분석에서 채웁니다."""
    cols = {t: {r[1] for r in db.execute(f'pragma table_info("{t}")')} for t in tables}
    text = lambda x: '' if x is None or str(x).strip() in ('', '-') else re.sub(r'\.0$', '', str(x).strip())
    out = {}
    if {'옵션 ID', '등록상품 ID', 'SKU ID', '등록상품명', '옵션명', '상품등급'} <= cols.get('stock', set()):
        for o, *v in db.execute('select "옵션 ID","등록상품 ID","등록상품명","옵션명","SKU ID","상품등급" from stock'):
            out[text(o)] = [*map(text, v), '']
    for t in ('options', 'monthly_options'):
        if {'옵션 ID', '등록상품ID', '상품명', '옵션명'} <= cols.get(t, set()):
            for o, p, name, item in db.execute(f'select "옵션 ID","등록상품ID","상품명","옵션명" from {t}'):
                name, item = text(name), text(item)
                if text(o) not in out:      # 판매분석의 옵션명은 상품명으로 시작하므로 앞부분을 뗍니다
                    out[text(o)] = [text(p), name, item[len(name):].lstrip(', ') if name and item.startswith(name) else item, '', '', '']
    if {'옵션ID', '노출상품ID'} <= cols.get('stats30', set()):
        for o, p in db.execute('select "옵션ID","노출상품ID" from stats30'):
            if text(o) in out:
                out[text(o)][5] = text(p)
    return out


def coming(db, day):
    """쿠팡 센터에 아직 들어가지 않은 입고. [[옵션, 도착 예정일, 수량]]. 예정일이 지난 요청은 쿠팡 재고 자료에서도 빠져 있어 뺍니다."""
    got = {}
    for o, d, want, came in db.execute('select "옵션 ID","입고일 (EDD)","입고요청수량","센터입고수량" from inbound'):
        d = f'{str(d)[:4]}-{str(d)[4:6]}-{str(d)[6:8]}'
        rest = round(float(want or 0)) - round(float(came or 0))
        if d >= day and rest > 0:
            got[o, d] = got.get((o, d), 0) + rest
    return [[o, d, q] for (o, d), q in sorted(got.items(), key=lambda x: (x[0][1], x[0][0]))]


def bill(db):
    """날마다 청구된 광고비(부가세 제외). 청구서 기간 안에서 줄이 없는 날은 0원입니다."""
    got = {}
    for d, v in db.execute('select "날짜","청구 가능 광고비" from ad_bill_raw'):
        m = re.fullmatch(r'(\d{4})년 (\d\d)월 (\d\d)일', d or '')
        if m:
            got['-'.join(m.groups())] = got.get('-'.join(m.groups()), 0) + round(float(v or 0))
    if not got:
        return {}
    a, b = (dt.date.fromisoformat(f(got)) for f in (min, max))
    return {k: got.get(k, 0) for k in ((a + dt.timedelta(days=i)).isoformat() for i in range((b - a).days + 1))}


def camps(db, link):
    """캠페인별 청구액(부가세 제외) [이름, 옵션 ID들, 시작일, 끝일, 금액]. 날짜별 청구서가 있으면 하루 한 줄,
    월 합계만 있는 달은 광고 보고서에 있던 금액을 빼고 보고서 다음 날부터 그달 말일까지 한 줄입니다."""
    owner, out, day = link['연결'], [], None
    for d, name, v in db.execute('select "날짜","캠페인명","청구 가능 광고비" from ad_bill_raw order by rowid'):
        m = re.fullmatch(r'(\d{4})년 (\d\d)월 (\d\d)일', d or '')
        if m or d:
            day = '-'.join(m.groups()) if m else None
        elif day and name:
            out.append([name, owner.get(name, []), day, day, round(float(v or 0))])
    a = dt.date.fromisoformat(link['보고서끝']) + dt.timedelta(days=1)
    b = (a.replace(day=1) + dt.timedelta(days=32)).replace(day=1) - dt.timedelta(days=1)
    for name, v in db.execute('select "캠페인",sum("청구가능액") from campaign where "월"=? group by 1', (link['보고서끝'][:7],)):
        left = round(float(v or 0) - link['보고서'].get(name, 0))
        if left > 0:
            out.append([name, owner.get(name, []), a.isoformat(), b.isoformat(), left])
    return out


def stock(db):
    """보관 기간, 원가표에 없는 상품의 추정 원가, 중국에서 아직 다 나오지 않은 발주. 발주번호는 넣지 않습니다."""
    n = lambda x: 0 if x in (None, '', '-') else abs(round(float(str(x).replace(',', ''))))
    age, cost, name = {}, {}, {}
    part = ','.join(f'"보관기간별 판매가능재고 (전일자 기준) {x}"' for x in ('1~30일', '31~45일', '46~60일', '61~120일', '121~180일', '181일+'))
    for o, *v in db.execute(f'select "옵션 ID",{part} from stock'):
        v = [n(x) for x in v]
        if any(v):
            old = age.get(o, [0, 0, 0])
            age[o] = [a + b for a, b in zip(old, [v[0], v[1] + v[2], sum(v[3:])])]
    first, sure = {}, {}
    for o, title, grade, q, sku, how, price, unit in db.execute('select option_id,product,grade,qty,cn_sku,match_type,price,unit_cost from sellout'):
        name[o] = title
        if q and unit:
            cost[o] = [n(unit), n(price)]
        if sku and (sku not in first or grade == 'NEW'):
            first[sku], sure[sku] = o, how in ('명칭일치', '규격후보')      # 수동후보는 사람이 확인하기 전까지 발주량에서 빼지 않습니다
    def owner(k, item):
        want = next((b for a, b in OWNER if a in item), None)
        return next((o for o, t in name.items() if want and want in t), first.get(k, ''))
    wait = [[owner(k, item), item[:60], *(lambda q, ok: (q, state, d, ok))(*sets(item, n(q), sure.get(k, False)))] for d, state, k, item, q in db.execute('''
        select o.ordered_on,o.status,a.canonical,max(l.item),sum(l.qty) from cn_orders o join cn_lines l using(po) join cn_alias a on a.sku=l.sku
        where o.status in ('부분입고','입고완료','부분출고') group by 1,2,3 order by 1,5 desc''')]
    total, count = db.execute("select sum(total_fen),count(*) from cn_orders where status not in ('캔슬','견적대기')").fetchone()
    return {'보관': age, '추정원가': cost, '이름': name, '발주': {'위안': (total or 0) / 100, '건수': count, '대기': wait}}


def join(s, got):
    """운영 시트에 이미 있는 달은 시트를 그대로 씁니다."""
    sheet = s.setdefault('시트', {})
    sheet['월별'] = {**got['월별'], **sheet.get('월별', {})}
    s['로켓'] = {k: got[k] for k in ('기준일', '정산', '반품', '보관', '추정원가', '발주', '입고예정', '광고일', '광고캠페인', '상품표') if k in got}
    for o, n in got.get('이름', {}).items():
        s.setdefault('상품명', {})[o] = s.get('상품명', {}).get(o) or n


if __name__ == '__main__':
    import base64

    import build
    out = Path(__file__).resolve().parent.parent / 'rocket.enc'
    out.write_bytes(build.lock(base64.b64decode(os.environ['DATA_KEY']), json.dumps(reduce(sys.argv[1], sys.argv[2], json.loads(Path(sys.argv[3]).read_text()) if len(sys.argv) > 3 else None), ensure_ascii=False).encode()))
    print(f'{out.name} {out.stat().st_size:,}바이트')
