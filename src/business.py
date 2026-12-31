"""전체 상품 대시보드에 쓸 자료를 만듭니다. 상호·상품 연결표·설명글은 코드가 아니라 잠근 자료에 있습니다."""
import datetime as dt
import re

import files
import book
import coupang
from vertic import KST, Stop, landed

norm = lambda x: re.sub(r'[\s,·ㅣ|]+', '', x)

# 결제 매출 3,500만원마다 500만원이 취소된다고 봅니다. ops.html의 CR과 같은 값입니다
PROMO = .07      # 체험단비 = 취소 뺀 매출의 7%. 광고비와 더해 광홍비로 셉니다
CUT = 500 / 3500


def read_master(s, rows):
    """마진계산기의 모든 상품을 {상품키|이름: [이름, 원가, 수수료율, 그로스비, 판매가]}로 읽습니다."""
    head = next((i for i, r in enumerate(rows[:10]) if {'원가', '그로스 수수료', '상품키'} <= {re.sub(r'\s+', ' ', x).strip() for x in r}), None)
    if head is None:
        raise Stop('마진계산기 시트에서 상품키 열을 찾지 못해 이전 원가를 쓰고 있습니다.')
    col = {re.sub(r'\s+', ' ', c).strip(): i for i, c in reversed(list(enumerate(rows[head])))}
    word = next(i for c, i in col.items() if c.startswith('키워드 ('))

    def num(x):
        x = re.sub(r'[^\d.\-]', '', x)
        try:
            return float(x)
        except ValueError:
            return 0

    out, names = {}, {}
    for r in rows[head + 1:]:
        key = r[col['상품키']].strip() if len(r) > col['상품키'] else ''
        if not key:
            continue
        key += '|' + norm(r[word])          # 2차 사입 행은 상품키가 1차와 같아 이름까지 붙여 구분합니다
        cost, gros, price = (num(r[col[c]]) for c in ('원가', '그로스 수수료', '판매가'))
        cost = landed(r[col['위안화']] if '위안화' in col else '', cost)
        fee = round(num(r[col['판매 수수료']]) / 100, 5)
        ok = 0 < cost < 1e6 and 0 <= gros < 1e5 and price > 0 and 0 < fee < .3
        out[key] = [r[word].strip()] + ([cost, fee, gros, price] if ok else [])
        if r[0].strip():
            names[norm(r[0])] = key
    if len(out) < len(s.get('정리본', {})) * .7:
        raise Stop('마진계산기 시트의 상품이 크게 줄어 이전 원가를 쓰고 있습니다.')
    s['정리본'], s['정리본이름'] = out, names


# 쿠팡 상품명과 정리본 이름이 달라 자동으로 이어지지 않는 상품
SAME = (('등나무 덩굴잎', '인조 등나무 덩굴잎'), ('6mm 아일렛 세트', '6mm 아일렛 세트 — 금·은 각 150쌍＋플라이어·펀치'), ('주얼리 보관 앨범', '쥬얼리 보관용 포켓 앨범'),
        ('RFID 여권 파우치', '가족용 RFID 여권 파우치'), ('RFID차단 여권 케이스', '가족용 RFID 여권 파우치'))


def fill(s, P, L, base):
    """정리본에 없는 상품은 운영 시트의 판매 1묶음 원가를 넣습니다. 수수료율과 그로스비는 시트의 기본 가정, 판매가는 실제 평균 판매단가입니다."""
    x = s.get('시트')
    if not x or not x.get('가정'):
        return
    items = [(n + ' ' + u, c) for n, u, c, _ in x['원가']]
    sold = {}
    for _, i, q, a, _ in L:
        v = sold.setdefault(i, [0, 0])
        v[0], v[1] = v[0] + q, v[1] + a
    for i, p in enumerate(P):
        c = None if p[2] else book.match(p[1] + ' ' + p[0], items)
        q, a = sold.get(i, (0, 0))
        if c and q:
            p[2], p[4] = [c, *x['가정'], round(a / q)], '시트 원가'


def settled(s, P, L, base, option):
    """({달: 실제 손익}, {달: [수수료 배율, 그로스비 배율, 쿠폰·보상·취소 차이율]}).
    배율은 화면의 식(결제 매출과 수량 × (1 − CUT))으로 계산한 광고 전 마진 합계가 그 달 정산과 같아지게 맞춥니다."""
    r, real, fx = s.get('로켓', {}), {}, {}
    if not r:
        return real, fx
    began = dt.datetime.fromtimestamp(base / 1000, KST).date()
    last = (dt.date.fromisoformat(r['기준일']) - began).days       # 정산은 기준일 전날까지입니다
    paid, seen = {}, {}
    for h, i, q, a, _ in L:
        k = (began + dt.timedelta(days=h // 24)).strftime('%Y-%m')
        for box, use in ((paid, True), (seen, h // 24 < last)):
            v = box.setdefault(k, {}).setdefault(i, [0, 0])
            v[0], v[1] = v[0] + a * use, v[1] + q * use
    for k, v in r['정산'].items():
        net = {i: [*z] for i, z in paid.get(k, {}).items()}
        for o, z in s.get('시트', {}).get('월별', {}).get(k, {}).items():
            if o in option and option[o] in net:
                net[option[o]][0] -= z[2]
                net[option[o]][1] -= z[3]
        total, bare = sum(z[0] for z in net.values()), sum(z[0] for i, z in net.items() if not P[i][2])
        share = min(1, v[0] / total) if total > 0 else 1        # 정산이 하루 이틀 덜 잡힌 달은 원가도 그만큼만 셉니다
        cost = share * sum(z[1] * P[i][2][0] for i, z in net.items() if P[i][2])
        sale, ship, fee, coupon, _, truck, live, back = v
        real[k] = [*v, round(cost), bare]
        rows = [(a * (1 - CUT), q * (1 - CUT), P[i][2]) for i, (a, q) in seen.get(k, {}).items() if P[i][2]]
        A, F, G, C = (sum(f(*z) for z in rows) for f in (lambda a, q, c: a, lambda a, q, c: a * c[1], lambda a, q, c: q * c[2], lambda a, q, c: q * c[0]))
        if A > 0 and F > 0 and G > 0 and total > 0:
            own = 1 - bare / total      # 원가를 모르는 상품의 몫은 뺍니다
            left = (sale - ship - fee - coupon - truck - live + back) * own - cost
            fx[k] = [fee * own / F, ship * own / G, 1 - (left + (fee + ship) * own + C) / A]
    return real, fx


def current(cost, fx, price):
    """정리본의 [원가, 수수료율, 그로스비, 판매가]를 가장 최근 정산과 실제 판매가에 맞춥니다."""
    if not cost or not fx:
        return cost
    fee, ship, rest = fx[max(fx)]
    return [cost[0], (cost[1] * fee + rest) / 1.1, cost[2] * ship / 1.1, price or cost[3]]


def by_option(s, option, film, where, P, history):
    """원가표 이름으로 합친 칸을 옵션 ID마다 다시 나눕니다. 원가는 합친 칸의 것을 그대로 써 합계가 달라지지 않습니다.
    판매도 재고도 없지만 센터로 오는 중인 옵션은 새 칸으로 넣습니다."""
    book = s.get('로켓', {}).get('상품표', {})
    coming = {o for o, *_ in s.get('로켓', {}).get('입고예정', [])} - set(option)
    keys = sorted(option) + sorted(coming)
    latest = s['재고기록'][max(s['재고기록'])]
    rows = []
    for o in keys:
        first, _, rest = (book.get(o, ['', ''])[1] or s['상품명'].get(o) or f'이름 없는 옵션 {o}').partition(' ')
        old = P[option[o]] if o in option else [rest or first, s['사업']['브랜드'].get(first, first), None, None, '']
        rows.append([*old[:3], latest[o][0] if o in latest else None, old[4]])
    at = {o: i for i, o in enumerate(keys)}
    lines = [[d, at[o], v[0]] for d, x in history for o, v in sorted(x.items()) if o in at]
    return rows, at, {at[o]: c for o, c in where.items() if o in at}, lines


def payload(s, out=None, each=False):
    """each가 참이면 같은 원가를 쓰는 옵션도 합치지 않고 옵션 ID마다 한 칸을 만듭니다."""
    text, master = s['사업'], s.get('정리본', {})
    word = {}
    for k, v in master.items():
        word.setdefault(norm(v[0]), k)
    latest = s['재고기록'][max(s['재고기록'])]
    for d in sorted(s['재고기록'])[:-60]:       # 오래된 기록은 재고나 판매가 있던 옵션만 둡니다
        s['재고기록'][d] = {o: v for o, v in s['재고기록'][d].items() if v[0] or v[1]}
    P, index, option, film = [], {}, {}, {}
    codes = [p['코드'] for p in s['규격']]
    where = {o: codes.index(c) for o, c in s['옵션'].items() if c in codes}
    names = {o: n for x in (s.get('시트', {}).get('이름', {}), s['상품명']) for o, n in x.items() if n}
    old = {o for x in s.get('시트', {}).get('월별', {}).values() for o, v in x.items() if v[1]}
    for o in sorted({r[1] for r in s['원장']} | {o for o, v in latest.items() if v[0]} | old):
        name = names.get(o) or f'이름 없는 옵션 {o}'
        first, _, rest = name.partition(' ') if o in names else ('그 밖', '', name)
        key, how = text['연결'].get(o) or (None, '')
        if key and key not in master:       # 정리본에서 이름을 고친 상품은 상품키가 하나뿐일 때만 이어 줍니다
            same = [k for k in master if k.split('|')[0] == key.split('|')[0]]
            key = same[0] if len(same) == 1 else None
        if key not in master:
            key, how = s.get('정리본이름', {}).get(norm(name)), '이름'
        if key not in master and o in where:       # 같은 규격의 다른 옵션이 이어져 있으면 그 상품으로 봅니다
            key = next((k for z, c in where.items() if c == where[o] and (k := (text['연결'].get(z) or (None,))[0]) in master), None)
        if key not in master:
            key = next((word[norm(b)] for a, b in SAME if a in name and norm(b) in word), None)
            how = '이름'
        if key:
            key = word.get('(2차)' + norm(master[key][0]), key)     # 1차 사입 행이면 지금 쓰는 2차 행으로
        k = key or o
        if k not in index:
            index[k] = len(P)
            fin = None
            if key:
                label = re.sub(r'^\(2차\) ', '', master[key][0])
                label = re.sub(r'\s+', ' ', re.split(text['이름자르기'], label)[0]).strip() or rest
                fin = master[key][1:] or None
                if fin and not fin[0]:       # 정리본에 원가가 0원이면 아직 모르는 상품입니다
                    fin = None
            else:
                label, how = rest or name, ''
            P.append([label[:52], text['브랜드'].get(first, first), fin, None, how])
        option[o] = index[k]
        if o in where:
            film[index[k]] = where[o]
        if o in latest:
            P[index[k]][3] = (P[index[k]][3] or 0) + latest[o][0]
    base = int(dt.datetime.fromtimestamp(s['원장'][0][0] / 1000, KST).replace(hour=0, minute=0, second=0, microsecond=0).timestamp() * 1000)
    L = [[(r[0] - base) // 3600000, option[r[1]], r[2], round(r[3]), r[4]] for r in s['원장']]
    history = []
    for d, x in sorted(s['재고기록'].items())[-90:]:
        day = {}
        for o, v in x.items():
            if o in option:
                day[option[o]] = day.get(option[o], 0) + v[0]
        history += [[d, i, q] for i, q in sorted(day.items())]
    fill(s, P, L, base)
    for o, (cost, price) in s.get('로켓', {}).get('추정원가', {}).items():        # 어느 원가표에도 없는 상품은 직접 정리한 추정 원가를 씁니다
        p = P[option[o]] if o in option else None
        if p and not p[2]:
            p[2], p[4] = [cost, *s['시트']['가정'], price], '추정 원가'
    real, fx = settled(s, P, L, base, option)
    if each:
        was = option        # 이름으로 합치던 칸 번호. 예전 상세 링크를 옵션 ID로 바꿀 때 씁니다
        P, option, film, history = by_option(s, option, film, where, P, sorted(s['재고기록'].items())[-90:])
        L = [[(r[0] - base) // 3600000, option[r[1]], r[2], round(r[3]), r[4]] for r in s['원장']]
    done, price = (dt.date.fromisoformat(s['판매기준일']) - dt.datetime.fromtimestamp(base / 1000, KST).date()).days, {}
    for days in (28, 10 ** 6):      # 최근 28일 평균 결제 단가, 없으면 전체 기간 평균
        got = {}
        for h, i, q, a, _ in L:
            if done - days < h // 24 <= done:
                v = got.setdefault(i, [0, 0])
                v[0], v[1] = v[0] + a, v[1] + q
        price = {**{i: round(a / q) for i, (a, q) in got.items() if q}, **price}
    if out is not None:
        out.update(was={option[o]: i for o, i in was.items()} if each else {}, option=option, film=film, real=real, fx=fx, price=price)
    P = [[*p[:2], current(p[2], fx, price.get(i)), *p[3:], p[2]] for i, p in enumerate(P)]
    return {'fx': fx, 'P': P, 'L': L, 'ad': s.get('광고전체', []), 'base': base, 'now': int(dt.datetime.fromisoformat(s['수집']).timestamp() * 1000) if s.get('수집') else s['원장'][-1][0],
            'shop': text['상호'], 'cut': CUT, 'plan': text['기획'], 'sh': history, 'adday': text['광고일계'], 'exp': PROMO,
            'goal': text['목표'], 'set': {k: s['설정'][k] for k in ('발주 소요일', '안전재고', '목표 재고')}, 'miss': text['미연동'], 'tb': tables(s)}


def tables(s):
    """데이터베이스 화면의 표. [이름, 출처, 갱신 방식, 열 이름, 왼쪽 정렬 열 수, 행, 시작일, 끝일]"""
    spec = {p['코드']: p['규격'] for p in s['규격']}
    day = lambda d: f'{str(d)[:4]}-{str(d)[4:6]}-{str(d)[6:8]}'
    span = lambda rows: [rows[0][0], rows[-1][0]] if rows else ['', '']
    ads = [[day(r[0]), r[1], r[2], r[3], r[4], r[5]] for r in s.get('광고전체', [])]
    film = [[day(r[0]), spec.get(s['옵션'].get(str(r[1])), ''), r[2], *r[4:]] for r in s['광고']]
    back = [[m, spec[k], a, b] for m, k, a, b in s['반품']]
    cost = [[re.sub(r'\s+', ' ', v[0])[:60], *(v[1:] or [''] * 4)] for v in s.get('정리본', {}).values() if v[0]]
    out = [['원가표 전체', '마진계산기', '자동', ['상품', '원가', '수수료율', '그로스비', '판매가'], 1, cost, '', ''],
           ['광고 브랜드별', '광고 보고서', '파일', ['날짜', '브랜드', '광고비', '광고 매출', '클릭', '노출'], 2, ads, *span(ads)],
           ['필름 광고 상세', '광고 보고서', '파일', ['날짜', '규격', '영역', '노출', '클릭', '광고비', '판매 1일', '매출 1일', '판매 14일', '매출 14일'], 3, film, *span(film)],
           ['필름 반품·취소', '예전 시트', '보관', ['월', '규격', '판매', '취소·반품'], 2, back, *span(back)],
           ['키워드', '예전 시트', '보관', ['키워드', '구분', '한 달 순위', '하루 순위'], 2, [[r[0], r[1], r[9] or '', r[10] or ''] for r in s['키워드']], '', '']]
    return out + s['사업']['보관표']


def spread(rows, sold):
    """캠페인 청구액을 광고한 옵션에 [날, 옵션, 금액, 캠페인 번호]로 나눕니다. 옵션이 여럿이면 캠페인 기간의 매출 비율,
    여러 날을 합친 금액이면 그 옵션의 날마다 매출 비율입니다. 매출이 없으면 똑같이 나눕니다. 이을 옵션이 없으면 옵션 칸이 None입니다."""
    names, out, when = [], [], {}
    share = lambda v, w: [v * x / sum(w) for x in w] if sum(w) else [v / len(w)] * len(w)
    for name, _, a, b, _ in rows:
        old = when.get(name, (a, b))
        when[name] = (min(old[0], a), max(old[1], b))
    for name, opts, a, b, v in rows:
        if name not in names:
            names.append(name)
        lo, hi = when[name]
        for o, part in zip(opts or [None], share(v, [sum(sold.get((d, o), 0) for d in range(lo, hi + 1)) for o in opts or [None]])):
            days = range(a, b + 1)
            out += [[d, o, round(x, 2), names.index(name)] for d, x in zip(days, share(part, [sold.get((d, o), 0) for d in days])) if x]
    return names, out


def ops(s, each=False):
    """운영 화면 자료. 전체 상품을 같은 계산으로 보고, 필름은 규격 코드를 함께 답니다. each가 참이면 옵션 ID마다 한 칸입니다."""
    m = {}
    x = payload(s, m, each)
    text, sheet, side, base = s['사업'], s.get('시트', {}), m['option'], x['base']
    day = lambda d: (dt.date.fromisoformat(d) - dt.datetime.fromtimestamp(base / 1000, KST).date()).days
    num = lambda d: f'{str(d)[:4]}-{str(d)[4:6]}-{str(d)[6:8]}'
    maybe = lambda d: day(d) if d else None
    codes = {p['코드']: p for p in s['규격']}
    first, home = {}, {}
    for i, c in m['film'].items():
        first[i] = s['규격'][c]
        home.setdefault(s['규격'][c]['코드'], i)
    at = lambda o: side.get(str(o), home.get(o))
    specs = []
    for i, (label, brand, _, _, how, fin) in enumerate(x['P']):
        p = first.get(i)
        lost = brand == '버틱' and not p
        specs.append({'c': p['코드'] if p else '', 'l': p['규격'] if p else label, 'k': 'm' if p and p['코드'][2] != 'W' else 'w', 'b': brand, 'f': bool(p) or lost and '필름' in label,
                      'cost': [p['원가'], p['수수료율'], p['그로스비'], p['계산판매가']] if p else fin, 'how': '정리본' if fin and how not in ('시트 원가', '추정 원가') or p else how if fin else ''})
    for i, p in enumerate(specs):
        p['raw'], p['cost'] = p['cost'], current(p['cost'], m['fx'], m['price'].get(i))
    if each:
        origin, named = s.get('로켓', {}).get('상품표', {}), {o: n for d in (sheet.get('이름', {}), s['상품명']) for o, n in d.items() if n}
        for o, i in side.items():       # 이름은 쿠팡 원문, 원가표에서 온 짧은 이름은 검색에만 쓰는 별칭입니다
            pid, pname, item, sku, grade, shown = origin.get(o) or ['', named.get(o, ''), '', '', '', '']
            specs[i].update(id=o, pid=pid, pn=pname or named.get(o, ''), on=item, sku=sku, gr=grade, nid=shown, al=specs[i]['l'], oi=m['was'].get(i))
        sold = {}
        for _, i, q, *_ in x['L']:
            sold[i] = sold.get(i, 0) + q
        for c in set(m['film'].values()):       # 발주표는 규격 코드로 적으므로 가장 많이 팔린 옵션 하나에만 잇습니다
            same = [i for i, k in m['film'].items() if k == c]
            home[s['규격'][c]['코드']] = max(same, key=lambda i: (specs[i]['gr'] in ('', 'NEW'), sold.get(i, 0)))
        for i, p in enumerate(specs):
            p['main'] = not p['c'] or home.get(p['c']) == i
    lines = [[h, i, q, a, n] for h, i, q, a, n in x['L']]
    # 광고: 시트의 전체 상품 광고 + 그 뒤에 PC 폴더로 들어온 필름 광고
    ads, have = {}, {r[0] for r in sheet.get('광고', [])}
    rows = [(r[0], r[1], r[2], r[3:]) for r in sheet.get('광고', [])] + [(num(r[0]), str(r[1]), files.placement(r[2]), r[4:11]) for r in s['광고'] if num(r[0]) not in have]
    for d, o, where, v in rows:
        if at(o) is not None:
            z = ads.setdefault((day(d), at(o), where), [0] * 7)
            for j in range(7):
                z[j] += v[j]
    lost = {}
    for d, o, _, v in rows:
        if at(o) is None and v[2]:
            lost[day(d)] = lost.get(day(d), 0) + v[2]
    history = []
    for d, v in sorted(s['재고기록'].items()):
        got = {}
        for o, r in v.items():
            if o in side:
                got[side[o]] = got.get(side[o], 0) + r[0]
        history += [[day(d), i, q] for i, q in sorted(got.items())]
    done = day(s['판매기준일'])
    # 월별: 주문이 한 달을 다 덮으면 주문 원장, 아니면 시트의 월별 실적을 씁니다. 취소와 방문은 시트에만 있습니다
    began = dt.datetime.fromtimestamp(base / 1000, KST).date()
    month, whole = {}, {}
    for h, i, q, a, _ in lines:
        k = (began + dt.timedelta(days=h // 24)).strftime('%Y-%m')
        v = whole.setdefault(k, {}).setdefault(i, [0, 0])
        v[0], v[1] = v[0] + a, v[1] + q
    for k in sorted(set(whole) | set(sheet.get('월별', {}))):
        extra = {}
        for o, v in sheet.get('월별', {}).get(k, {}).items():
            if o in side:
                extra[side[o]] = [a + b for a, b in zip(extra.get(side[o], [0] * 7), v)]
        full = began.isoformat() < k + '-02' and (began.isoformat() < k or not extra)
        sale = whole.get(k, {}) if full or not extra else {i: v[:2] for i, v in extra.items()}
        month[k] = {'src': '주문' if full or not extra else '시트', 'more': bool(extra), 'part': not full and not extra and s.get('지난끝') != '첫 판매',
                    'rows': [[i, *sale.get(i, [0, 0]), *(extra[i][2:] if i in extra else [None] * 5)] for i in sorted(set(sale) | set(extra)) if any(sale.get(i, [0])) or any(extra.get(i, [0]))]}
    # 취소: 시트에 없는 달은 재고 API의 30일 판매수(취소를 뺀 값으로 봄)와 같은 30일의 주문 수를 견줍니다
    sold = {}
    for h, i, q, *_ in lines:
        z = sold.setdefault(i, {})
        z[h // 24] = z.get(h // 24, 0) + q
    def near(d):
        got = [k for k in s['재고기록'] if abs(day(k) - d) <= 10 and day(k) >= 30]
        if not got:
            return None
        k = min(got, key=lambda k: abs(day(k) - d))
        kept = {}
        for o, v in s['재고기록'][k].items():
            if o in side and v[1] is not None:
                kept[side[o]] = kept.get(side[o], 0) + v[1]
        rows = [[i, sum(q for d, q in sold.get(i, {}).items() if day(k) - 30 <= d < day(k)), v] for i, v in sorted(kept.items())]
        rows = [r for r in rows if r[1]]
        return {'day': day(k), 'rows': rows} if rows else None
    cut = {'last': near(done + 1)}
    for k, v in month.items():
        if not v['more']:
            end = day((dt.date.fromisoformat(k + '-28') + dt.timedelta(days=4)).replace(day=1).isoformat())
            cut[k] = near(min(end, done + 1))
    r_, real = s.get('로켓', {}), m['real']
    refund = {}
    for k, x_ in r_.get('반품', {}).items():
        for o, v in x_.items():
            if o in side:
                z = refund.setdefault((k, side[o]), [0, 0, 0])
                for j in range(3):
                    z[j] += v[j]
    last = real[max(real)] if real else None
    age = {}
    for o, v in r_.get('보관', {}).items():
        if o in side:
            age[side[o]] = [a + b for a, b in zip(age.get(side[o], [0, 0, 0]), v)]
    import incoming
    audit = incoming.project(s['incoming'], side, day, s) if s.get('incoming') else None
    order = dict(r_.get('발주', {}))
    if order:
        # 구 버전은 주문 전체 수량만 있어 잔량으로 사용할 수 없다.
        # 화면에 참고로만 보이고 합계와 권장 수량에는 넣지 않는다. 센터 도착 예정과 같은 물량인 부분출고는 뺀다.
        sent = {o for o, _, _ in r_.get('입고예정', [])}
        order['참고'] = [[side[o], q] for o, _, q, state, *_ in order.get('대기', []) if o in side and not (state == '부분출고' and o in sent)]
        order['대기'] = []
    f = s.get('파일', {})
    back = []
    for r in f.get('보고서', []):       # 화면에는 상품 순서로 바꾼 합계만 보냅니다
        r = {**{k: v for k, v in r.items() if k not in ('표시', '버전')}, '기간': [day(z) for z in r['기간']]}
        if r['유형'] == '반품':
            r['줄'] = [[day(d), at(o), why, q, loss] for d, o, why, q, loss in r['줄'] if at(o) is not None or not o]
            r['연결'] = [[day(p), at(o), a, b, maybe(z), q] for p, o, a, b, z, q in r['연결'] if at(o) is not None]
        elif r['유형'] == '배송':
            r['줄'] = [[day(d), at(o), q] for d, o, q in r['줄'] if at(o) is not None]
        elif r['유형'] == '지급 명세':
            r['줄'] = [[k, day(d), a] for k, d, a in r['줄']]
        elif r['종류'] == '광고':
            r['키워드'] = {**r['키워드'], '줄': r['키워드']['줄'][:300]}
        back.append(r)
    thirty = {}
    for h, i, q, *_ in lines:
        if done - 30 < h // 24 <= done:
            thirty[i] = thirty.get(i, 0) + q
    said = {}
    for o, v in s['재고']['옵션'].items():
        if o in side:
            said[side[o]] = said.get(side[o], 0) + v[2]
    returned = {}
    for o, v in sheet.get('재고', {}).items():
        if o in side and (v[0] or v[1]):
            z = returned.setdefault(side[o], [0, 0])
            z[0], z[1] = z[0] + v[0], z[1] + v[1]
    full = {o: n for x in (sheet.get('이름', {}), s['상품명']) for o, n in x.items() if n}
    names = [(full[o], i) for o, i in side.items() if o in full] + [(p[1] + ' ' + p[0], i) for i, p in enumerate(x['P'])]
    def owner(n):       # CN 발주 줄의 상품 이름을 화면 상품에 잇습니다
        size = re.search(r'([\d.]+)인치 ?\((\d+:\d+)\)', n)
        if '버틱' in n and size:
            return next((i for i, p in first.items() if p['코드'][2] == 'W' and size[1] + '인치' in p['규격'].replace(' ', '').replace('형', '인치') and size[2] in p['규격']), None)
        return next((i for i, (label, *_ ) in enumerate(x['P']) for a, b in SAME if a in n and a in label), None) if any(a in n for a, _ in SAME) else book.match(n, names)
    po = [[number, maybe(a), maybe(b), *map(maybe, sheet['쿠팡행'].get(ship, [None, None])), owner(n), n[:60], q, c] for number, a, ship, b, n, q, c in sheet.get('발주', [])]
    tab, ok = f.get('표', {}), s.get('성공', {})
    desk = {'po': [[r[0], maybe(r[1]), r[2], maybe(r[3]), maybe(r[4]), *r[5:]] for r in tab.get('발주/발주표.csv', [])],
            'paid': [[r[0], maybe(r[1]), r[2]] for r in tab.get('정산/입금표.csv', [])], 'cash': [[r[0], day(r[1]), *r[2:]] for r in tab.get('자금/자금표.csv', [])]}
    good = {k: ok.get(k) or (None if f'쿠팡 {k} 수집 확인' in s.get('오류', {}) else s.get('수집')) for k in ('판매', '재고')}
    kept = {t[0]: t[5] for t in text['보관표']}
    later = s.get('더', {})
    got = lambda k, none: later.get(k, {}).get('줄', none)
    best, tag = {}, {}
    for c in got('쿠폰', []):
        for o in c[5]:
            tag.setdefault(o, []).append(c)
    for o, (list_, sale, on) in got('판매가', {}).items():      # 같은 상품이 여러 옵션이면 가장 많이 팔리는 옵션을 봅니다
        if o in side:
            less = [z for z in (coupang.after(sale, c) for c in tag.get(o, [])) if z is not None]
            stock = s['재고기록'][max(s['재고기록'])].get(o, [0, 0])
            rank = (stock[1] or 0, stock[0] or 0)
            if side[o] not in best or rank > best[side[o]][0]:
                best[side[o]] = (rank, [side[o], list_, sale, min(less) if less else sale, on])
    more = {'price': [v for _, v in sorted(best.values(), key=lambda v: v[1][0])], 'coupon': [[*c[:5], sorted({side[o] for o in c[5] if o in side}), len(c[5])] for c in got('쿠폰', [])],
            'pay': got('지급', {}), 'ask': [[day(d), side.get(o), *z] for d, o, *z in got('문의', [])], 'at': {k: later[k]['때'] for k in ('판매가', '쿠폰', '지급', '문의') if k in later}, 'bad': later.get('오류', {})}
    camp = {}
    if each and r_.get('광고캠페인'):
        cash = {}
        for h, i, _, a, _ in lines:
            cash[h // 24, i] = cash.get((h // 24, i), 0) + a
        rows = [[n, sorted({side[o] for o in opts if o in side}), day(a), day(b), v] for n, opts, a, b, v in r_['광고캠페인']]
        names_, got_ = spread(rows, cash)
        camp = {'camp': got_, 'camps': names_, 'campDay': sorted({d for r in rows for d in range(r[2], r[3] + 1)} | {day(d) for d in r_.get('광고일', {})})}
    return {**camp, 'audit': audit, 'adlost': [[d, v] for d, v in sorted(lost.items())], 'adr': last[4] / last[0] if last and last[0] else 0, 'age': [[i, *v] for i, v in sorted(age.items())], 'eta': [[side[o], day(d), q] for o, d, q in r_.get('입고예정', []) if o in side], 'soon': [[s['상품명'].get(o) or '이름 없는 상품', day(d), q] for o, d, q in r_.get('입고예정', []) if o not in side], 'bill': [[day(d), v] for d, v in r_.get('광고일', {}).items()], 'order': {**order, '대기': [[side.get(o), n, q, k, day(d), ok] for o, n, q, k, d, ok in order['대기']]} if order else None,
            'fx': m['fx'], 'promo': PROMO, 'real': real, 'refund': [[k, i, *v] for (k, i), v in sorted(refund.items())], 'realDay': r_.get('기준일', ''), 'more': more, 'desk': desk, 'files': back, 'log': f.get('결과', []), 'settle': s.get('정산확인', {}), 'good': good, 'done': done, 'base': base, 'now': x['now'], 'specs': specs, 'L': lines, 'sh': history,
            'ads': [[*k, *v] for k, v in sorted(ads.items())], 'check': [[i, said[i], thirty.get(i, 0)] for i in sorted(said)], 'part': [], 'month': month, 'cut': cut,
            'cn': po, 'back': [[i, *v] for i, v in sorted(returned.items())], 'backDay': sheet.get('기준일', ''), 'kw': [[r[0], r[1], r[9], r[10]] for r in s['키워드']],
            'paidOct': kept.get('10월 실제 정산', []), 'daily': kept.get('마감한 일별 마진', []), 'began': s.get('지난끝', ''),
            'goal': [r for r in text['목표'] if r[3] != 'nv'], 'set': {k: s['설정'][k] for k in ('전환 잠정기간', '판단 최소 클릭수', '판단 최소 광고비', '발주 소요일', '안전재고', '목표 재고')},
            'events': [[day(s['문구']['변경일']), '가격 인하']] if s.get('문구', {}).get('변경일') else [], 'err': [[k, v] for k, v in s.get('오류', {}).items()], 'made': s['갱신']}
