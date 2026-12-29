"""전체 상품 대시보드에 쓸 자료를 만듭니다. 상호·상품 연결표·설명글은 코드가 아니라 잠근 자료에 있습니다."""
import datetime as dt
import re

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
