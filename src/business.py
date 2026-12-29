"""전체 상품 대시보드에 쓸 자료를 만듭니다. 상호·상품 연결표·설명글은 코드가 아니라 잠근 자료에 있습니다."""
import datetime as dt
import re

import files
from vertic import KST, Stop

norm = lambda x: re.sub(r'[\s,·ㅣ|]+', '', x)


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
        fee = round(num(r[col['판매 수수료']]) / 100, 5)
        ok = 0 < cost < 1e6 and 0 <= gros < 1e5 and price > 0 and 0 < fee < .3
        out[key] = [r[word].strip()] + ([cost, fee, gros, price] if ok else [])
        if r[0].strip():
            names[norm(r[0])] = key
    if len(out) < len(s.get('정리본', {})) * .7:
        raise Stop('마진계산기 시트의 상품이 크게 줄어 이전 원가를 쓰고 있습니다.')
    s['정리본'], s['정리본이름'] = out, names


def payload(s):
    text, master = s['사업'], s.get('정리본', {})
    word = {}
    for k, v in master.items():
        word.setdefault(norm(v[0]), k)
    latest = s['재고기록'][max(s['재고기록'])]
    for d in sorted(s['재고기록'])[:-60]:       # 오래된 기록은 재고나 판매가 있던 옵션만 둡니다
        s['재고기록'][d] = {o: v for o, v in s['재고기록'][d].items() if v[0] or v[1]}
    P, index, option = [], {}, {}
    for o in sorted({r[1] for r in s['원장']} | {o for o, v in latest.items() if v[0]}):
        name = s['상품명'].get(o) or f'이름 없는 옵션 {o}'
        first, _, rest = name.partition(' ') if o in s['상품명'] else ('그 밖', '', name)
        key, how = text['연결'].get(o) or (None, '')
        if key and key not in master:       # 정리본에서 이름을 고친 상품은 상품키가 하나뿐일 때만 이어 줍니다
            same = [k for k in master if k.split('|')[0] == key.split('|')[0]]
            key = same[0] if len(same) == 1 else None
        if key not in master:
            key, how = s.get('정리본이름', {}).get(norm(name)), '이름'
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
            else:
                label, how = rest or name, ''
            P.append([label[:52], text['브랜드'].get(first, first), fin, None, how])
        option[o] = index[k]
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
    return {'P': P, 'L': L, 'ad': s.get('광고전체', []), 'base': base, 'now': int(dt.datetime.fromisoformat(s['수집']).timestamp() * 1000) if s.get('수집') else s['원장'][-1][0],
            'shop': text['상호'], 'cut': text['취소율'], 'plan': text['기획'], 'sh': history, 'adday': text['광고일계'], 'exp': text['체험단율'],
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


def ops(s):
    """규격별 운영 화면 자료. 필름 옵션을 규격으로 묶고, 규격을 모르는 필름은 「미연결」로 남깁니다."""
    text = s['사업']
    codes = [p['코드'] for p in s['규격']]
    where = {o: codes.index(c) for o, c in s['옵션'].items() if c in codes}
    for o, n in s['상품명'].items():
        if o not in where and n.startswith('버틱') and '사생활' in n and '필름' in n:
            where[o] = len(codes)
    base = int(dt.datetime.fromtimestamp(s['원장'][0][0] / 1000, KST).replace(hour=0, minute=0, second=0, microsecond=0).timestamp() * 1000)
    day = lambda x: (dt.date.fromisoformat(x) - dt.datetime.fromtimestamp(base / 1000, KST).date()).days
    num = lambda x: f'{str(x)[:4]}-{str(x)[4:6]}-{str(x)[6:8]}'
    lines, whole = {}, {}
    for ms, o, q, a, n in s['원장']:
        h = (ms - base) // 3600000
        whole[h // 24] = whole.get(h // 24, 0) + round(a)
        if o in where:
            v = lines.setdefault((h, where[o]), [0, 0, 0])
            v[0], v[1], v[2] = v[0] + q, v[1] + round(a), v[2] + n
    ads, total = {}, {}
    for r in s['광고']:
        c = s['옵션'].get(str(r[1]))
        if c in codes:
            v = ads.setdefault((day(num(r[0])), codes.index(c), files.placement(r[2])), [0] * 7)
            for i, j in enumerate((4, 5, 6, 7, 8, 9, 10)):
                v[i] += r[j]
    for r in s.get('광고전체', []):
        d = day(num(r[0]))
        total[d] = total.get(d, 0) + r[2]
    history = []
    for d, x in sorted(s['재고기록'].items()):
        got = {}
        for o, v in x.items():
            if o in where:
                got[where[o]] = got.get(where[o], 0) + v[0]
        history += [[day(d), i, q] for i, q in sorted(got.items())]
    visits = {}
    for r in text['보관표'][0][5]:
        if r[1] == '버틱' and '사생활' in r[2]:
            v = visits.setdefault(r[0], [0] * 6)
            for i in range(6):
                v[i] += r[3 + i]
    specs = [{'c': p['코드'], 'l': p['규격'], 'k': 'm' if p['코드'][2] != 'W' else 'w', 'size': p.get('실측') or '', 'cost': [p['원가'], p['수수료율'], p['그로스비'], p['계산판매가']]} for p in s['규격']]
    specs.append({'c': '미연결', 'l': '미연결 옵션', 'k': 'x', 'size': '', 'cost': None})
    latest = s['재고기록'][max(s['재고기록'])] if s['재고기록'] else {}
    f, maybe = s.get('파일', {}), lambda x: day(x) if x else None
    side = lambda o: where.get(str(o), codes.index(o) if o in codes else None)
    done = day(s['판매기준일'])
    thirty = [0] * len(codes)
    for (h, i), v in lines.items():
        if i < len(codes) and done - 30 < h // 24 <= done:
            thirty[i] += v[0]
    back = []
    for r in f.get('보고서', []):       # 화면에는 규격 순서로 바꾼 합계만 보냅니다
        r = {**{k: v for k, v in r.items() if k not in ('표시', '버전')}, '기간': [day(x) for x in r['기간']]}
        if r['유형'] == '반품':
            r['줄'] = [[day(d), side(o), why, q, loss] for d, o, why, q, loss in r['줄'] if side(o) is not None or not o]
            r['연결'] = [[day(p), side(o), a, b, maybe(z), q] for p, o, a, b, z, q in r['연결'] if side(o) is not None]
        elif r['유형'] == '배송':
            r['줄'] = [[day(d), side(o), q] for d, o, q in r['줄'] if side(o) is not None]
        elif r['유형'] == '지급 명세':
            r['줄'] = [[k, day(d), a] for k, d, a in r['줄']]
        elif r['종류'] == '광고':
            r['키워드'] = {**r['키워드'], '줄': r['키워드']['줄'][:300]}
        back.append(r)
    tab, ok = f.get('표', {}), s.get('성공', {})
    desk = {'po': [[x[0], maybe(x[1]), x[2], maybe(x[3]), maybe(x[4]), *x[5:]] for x in tab.get('발주/발주표.csv', [])],
            'paid': [[x[0], maybe(x[1]), x[2]] for x in tab.get('정산/입금표.csv', [])], 'cash': [[x[0], day(x[1]), *x[2:]] for x in tab.get('자금/자금표.csv', [])]}
    good = {k: ok.get(k) or (None if f'쿠팡 {k} 수집 확인' in s.get('오류', {}) else s.get('수집')) for k in ('판매', '재고')}
    return {'desk': desk, 'files': back, 'log': f.get('결과', []), 'settle': s.get('정산확인', {}), 'good': good, 'done': done,
            'check': [[i, sum(v[2] for o, v in s['재고']['옵션'].items() if where.get(o) == i), thirty[i]] for i in range(len(codes))],
            'part': sorted({where[o] for o in s['옵션'] if o in where and o not in latest}), 'common': [[day(num(d)), x] for d, x in text['광고일계'].items()],
            'base': base, 'now': int(dt.datetime.fromisoformat(s['수집']).timestamp() * 1000) if s.get('수집') else s['원장'][-1][0],
            'specs': specs, 'L': [[h, i, *v, 0] for (h, i), v in sorted(lines.items())], 'rev': sorted(whole.items()), 'sh': history,
            'ads': [[*k, *v] for k, v in sorted(ads.items())], 'adAll': sorted(total.items()), 'exp': text['체험단율'], 
            'goal': [x for x in text['목표'] if x[3] != 'nv'], 'set': {k: s['설정'][k] for k in ('전환 잠정기간', '판단 최소 클릭수', '판단 최소 광고비')},
            'ret': [[m, codes.index(c), a, b] for m, c, a, b in s['반품'] if c in codes], 'visits': sorted([m, *v] for m, v in visits.items()),
            'events': [[day(s['문구']['변경일']), '가격 인하']] if s.get('문구', {}).get('변경일') else [],
            'err': [[k, v] for k, v in s.get('오류', {}).items()], 'made': s['갱신']}
