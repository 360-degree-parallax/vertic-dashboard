"""운영 시트의 다른 탭에서 실제 원가, CN 발주·출고, 반품, 상품별 광고를 읽습니다. 시트 주소는 잠근 자료에만 있습니다."""
import csv
import datetime as dt
import io
import re
import urllib.request
from concurrent.futures import ThreadPoolExecutor

from vertic import Stop

ALIASES = {'광고 성과': '광고원본', '판매 실적': '판매원본'}
TABS = tuple(ALIASES)


def source_tabs(gid):
    return {t: gid.get(t) or gid.get(ALIASES[t]) for t in TABS}



flat = lambda x: re.sub(r'\s+', '', x)
words = lambda x: {w for w in re.split(r'[^0-9a-z가-힣.]+', x.lower()) if w}


def num(x):
    x = re.sub(r'[^\d.\-]', '', x or '')
    try:
        return float(x)
    except ValueError:
        return None


def table(rows, *need):
    """머리글 줄을 찾아 열 이름으로 읽는 줄 목록을 돌려줍니다."""
    for i, r in enumerate(rows[:12]):
        head = [flat(c) for c in r]
        if all(n in head for n in need):
            return [dict(zip(reversed(head), reversed(r + [''] * (len(head) - len(r))))) for r in rows[i + 1:]]
    raise Stop('운영 시트에서 필요한 열을 찾지 못해 이전 값을 쓰고 있습니다: ' + ', '.join(need))


def number_day(x):
    m = re.search(r'(\d{2})(\d{2})(\d{2})\d?$', x)       # S-ABC260102, CK-S-ABC-M2601032
    try:
        return dt.date(2000 + int(m[1]), int(m[2]), int(m[3])).isoformat() if m else ''
    except ValueError:
        return ''


def costs(rows):
    out = []
    for r in table(rows, '상품명', '판매1묶음원가'):
        v = num(r['판매1묶음원가'])
        if r['상품명'].strip() and v and 0 < v < 1e6:
            out.append([r['상품명'].strip(), r.get('판매구성·단위', '').strip(), round(v, 1), r.get('원가상태', '').strip()])
    return out


def stock(rows):
    top = [c for r in rows[:3] for c in r]
    at = lambda k: next((top[i + 1] for i, c in enumerate(top[:-1]) if flat(c) == k), '')
    out = {r['옵션ID']: [int(num(r[k]) or 0) for k in ('최근30일판매', '최근30일반품', '입고예정재고')] for r in table(rows, '옵션ID', '최근30일판매', '최근30일반품', '입고예정재고') if r['옵션ID']}
    return at('원본기준일')[:10], out


def months(rows):
    """{달: {옵션: [총 매출, 총 판매수, 취소 금액, 취소 수량, 방문자, 장바구니, 주문]}}. 달이 엑셀 날짜 숫자로 적힌 줄도 읽습니다."""
    out = {}
    for r in table(rows, '옵션ID', '총매출(원)', '총판매수', '총취소금액(원)', '총취소된상품수', '방문자', '장바구니', '주문', '기준월'):
        m = r['기준월'].strip()
        if re.fullmatch(r'\d{5}', m):
            m = (dt.date(1899, 12, 30) + dt.timedelta(days=int(m))).isoformat()
        if re.match(r'20\d\d-\d\d', m) and r['옵션ID']:
            v = [abs(round(num(r[k]) or 0)) for k in ('총매출(원)', '총판매수', '총취소금액(원)', '총취소된상품수', '방문자', '장바구니', '주문')]
            old = out.setdefault(m[:7], {}).get(r['옵션ID'], [0] * 7)
            out[m[:7]][r['옵션ID']] = [a + b for a, b in zip(old, v)]
    return out


def orders(rows):
    """[발주번호, 발주일, 출고번호, 출고일, 상품, 수량, 판매수량당 원가], {출고번호: [쿠팡행 출고 첫날, 끝날]}"""
    got, send = {}, {}
    for r in table(rows, 'CN출고', '발주번호', '상품·판매구성', '판매수량환산'):
        ship, po, q = r['CN출고'].strip(), r['발주번호'].strip(), num(r['판매수량환산'])
        if ship.startswith('CK-') and number_day(po):       # 아래쪽 「FBC 출고 / CN출고」 표
            send.setdefault(po, []).append(number_day(ship))
        elif number_day(ship) and number_day(po) and q:
            v = got.setdefault((po, ship, r['상품·판매구성'].strip()), [0, None])
            v[0] += q
            v[1] = num(r.get('판매수량당원가'))
    return [[po, number_day(po), ship, number_day(ship), n, round(q), c and round(c, 1)] for (po, ship, n), (q, c) in got.items()], {k: [min(v), max(v)] for k, v in send.items()}


def assumed(rows):
    """원가표에 수수료가 없는 상품에 쓰는 시트의 기본 가정"""
    top = [c for r in rows[:3] for c in r]
    at = lambda k: next((num(top[i + 1]) for i, c in enumerate(top[:-1]) if flat(c) == k), None)
    fee, gros = at('수수료율'), at('그로스(원)')
    if fee and fee > 1:
        fee /= 100
    return [fee, gros] if fee and gros and fee < .3 else None


def adverts(rows):
    """모든 상품의 일별 광고 [날짜, 광고집행 옵션, 지면, 노출, 클릭, 광고비, 1일 판매, 1일 매출, 14일 판매, 14일 매출]"""
    import files
    out = {}
    for r in table(rows, '날짜', '광고집행옵션ID', '광고노출지면', '광고비', '총전환매출액(14일)'):
        d = re.sub(r'\D', '', r['날짜'])[:8]
        if len(d) == 8:
            v = out.setdefault((f'{d[:4]}-{d[4:6]}-{d[6:]}', r['광고집행옵션ID'], files.placement(r['광고노출지면'])), [0] * 7)
            for i, k in enumerate(('노출수', '클릭수', '광고비', '총판매수량(1일)', '총전환매출액(1일)', '총판매수량(14일)', '총전환매출액(14일)')):
                v[i] += num(r[k]) or 0
    return [[*k, *map(round, v)] for k, v in sorted(out.items())]


def fetch(url):
    def get(u):
        with urllib.request.urlopen(u, timeout=60) as r:
            return r.read().decode('utf-8-sig')
    root = url.split('/export')[0]
    page = get(root + '/htmlview').replace('\\/', '/').replace('\\x3d', '=').replace('\\u003d', '=')
    gid = dict(re.findall(r'name: "([^"]+)", pageUrl: "[^"]*?gid=(\d+)', page))
    want = source_tabs(gid)
    if not all(want.values()):
        raise Stop('운영 시트에서 탭을 찾지 못해 이전 값을 쓰고 있습니다: ' + ', '.join(t for t in TABS if not want[t]))
    with ThreadPoolExecutor(3) as e:
        text = list(e.map(lambda t: get(f'{root}/export?format=csv&gid={want[t]}'), TABS))
    return {t: list(csv.reader(io.StringIO(x))) for t, x in zip(TABS, text)}


def refresh_book(s, _):
    try:
        T = fetch(s['원가시트'])
    except (OSError, csv.Error):
        raise Stop('운영 시트에 접속하지 못해 이전 원가·발주 자료를 쓰고 있습니다.')
    # 수동 발주·기준일별 재고·보조 원가는 마지막 보관본만 유지한다.
    # 실시간 원가와 재고는 refresh_cost, refresh_stock에서 별도로 갱신한다.
    prev = s.get('시트', {})
    names = dict(prev.get('이름', {}))
    for r in table(T['판매 실적'], '옵션ID', '옵션명'):
        if r['옵션ID'] and r['옵션명'].strip():
            names[r['옵션ID']] = re.sub(r'\s+', ' ', r['옵션명']).strip()
    monthly, ads = months(T['판매 실적']), adverts(T['광고 성과'])
    if (prev.get('광고') and not ads) or (prev.get('월별') and not monthly):
        raise Stop('판매 또는 광고 원본이 비어 이전 값을 유지합니다.')
    s['시트'] = {**prev, '이름': names, '월별': monthly, '광고': ads}


def match(name, items):
    """쿠팡 상품명과 단어가 가장 많이 겹치는 줄. 1·2등이 비슷하면 잇지 않습니다. items = [(이름, 값)]"""
    w = words(name)
    rank = sorted(((len(w & words(n)) / max(1, len(w | words(n))), i) for i, (n, _) in enumerate(items)), reverse=True)
    if rank and rank[0][0] >= .5:
        best = items[rank[0][1]][1]
        near = next((x for x, i in rank if items[i][1] != best), 0)      # 값이 같은 줄끼리는 비슷해도 됩니다
        if rank[0][0] - near > .02:
            return best
