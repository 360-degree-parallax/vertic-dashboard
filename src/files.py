"""컴퓨터의 자료 폴더에 넣은 보고서와 입력표를 읽습니다.
원본, 주문번호, 메모는 컴퓨터 밖으로 보내지 않고 날짜·옵션·사유별 합계만 남깁니다."""
import csv, datetime as dt, hashlib, hmac, io, re, zipfile
import xml.etree.ElementTree as ET
from collections import defaultdict
from pathlib import Path

VERSION = 1                 # 읽는 방법이 바뀌면 올립니다. 올리면 예전 파일도 다시 읽습니다
KINDS = ('광고', '정산', '반품', '발주', '자금')
TABLES = {                  # 직접 채우는 표. 없으면 머리글만 있는 파일을 만듭니다
    '발주/발주표.csv': ['SKU', '발주일', '수량', '판매가능 예정일', '실제 판매가능일', '상태', '조달일수', '안전일수', '발주 묶음'],
    '정산/입금표.csv': ['지급회차', '입금일', '입금액'],
    '정산/확인할달.csv': ['마감월'],
    '자금/자금표.csv': ['구분', '날짜', '금액', '상태', '지급회차', '정산에서 차감'],
}
NAMES = {                   # 보고서마다 다른 열 이름. 앞에 있는 이름을 먼저 씁니다
    '날짜': ['날짜', '일자'], '집행': ['광고집행 옵션ID', '광고집행 옵션 ID'], '지면': ['광고 노출 지면', '노출 지면', '노출지면'], '전환': ['광고전환매출발생 옵션ID', '광고전환매출발생 옵션 ID'],
    '노출': ['노출수'], '클릭': ['클릭수'], '비용': ['광고비', '집행 광고비', '광고비(원)'], '수1': ['총 판매수량(1일)', '총 판매수량 (1일)'], '액1': ['총 전환매출액(1일)', '총 전환매출액 (1일)'],
    '수14': ['총 판매수량(14일)', '총 판매수량 (14일)', '총 판매수량'], '액14': ['총 전환매출액(14일)', '총 전환매출액 (14일)', '총 전환매출액', '광고 전환 매출'],
    '키워드': ['키워드'], '검색어': ['검색어'],
    '반품일': ['반품일', '반품완료일', '반품 완료일', '반품접수일', '접수일'], '수량': ['반품수량', '반품 수량', '수량'], '사유': ['반품사유', '반품 사유', '사유'], '옵션': ['옵션ID', '옵션 ID', '노출옵션ID', 'SKU'],
    '주문': ['주문번호', '주문 번호', '원주문번호'], '결제일': ['결제일', '주문일', '결제일시'], '확정일': ['반품확정일', '확정일', '반품완료일', '반품 완료일'], '배송완료일': ['배송완료일', '배송 완료일'], '배송수량': ['배송수량', '배송 수량'],
    '상태': ['반품상태', '반품 상태', '진행상태', '상태'], '유형': ['유형', '구분', '접수유형'], '접수': ['반품접수번호', '접수번호', '반품번호'], '손실': ['반품손실액', '손실액', '반품 손실액'],
    '회차': ['지급회차', '정산회차', '회차'], '예정일': ['지급예정일', '정산예정일', '지급 예정일', '지급일', '정산일'], '확정액': ['확정지급액', '최종지급액', '지급확정액', '확정액', '최종 지급액', '지급액'],
}


class Bad(Exception):
    """읽지 못한 파일. 기존 자료는 그대로 둡니다."""


# ---------- 표 읽기
def read_sheets(p):
    """[(시트 이름, 줄들)]"""
    p = Path(p)
    if p.suffix.lower() == '.csv':
        raw = p.read_bytes()
        try:
            text = raw.decode('utf-8-sig')
        except UnicodeDecodeError:
            try:
                text = raw.decode('cp949')
            except UnicodeDecodeError:
                raise Bad('글자를 읽을 수 없는 CSV입니다')
        return [('CSV', list(csv.reader(io.StringIO(text))))]
    if p.suffix.lower() != '.xlsx':
        raise Bad('xlsx와 csv만 읽을 수 있습니다')
    n, rel = '{http://schemas.openxmlformats.org/spreadsheetml/2006/main}', '{http://schemas.openxmlformats.org/officeDocument/2006/relationships}'
    try:
        with zipfile.ZipFile(p) as z:
            names = z.namelist()
            shared = [''.join(t.text or '' for t in i.iter(n + 't')) for i in ET.fromstring(z.read('xl/sharedStrings.xml'))] if 'xl/sharedStrings.xml' in names else []
            paths = sorted((x for x in names if re.fullmatch(r'xl/worksheets/sheet\d+\.xml', x)), key=lambda x: int(re.search(r'\d+', x)[0]))
            title = {}
            if 'xl/workbook.xml' in names and 'xl/_rels/workbook.xml.rels' in names:
                link = {r.get('Id'): 'xl/' + r.get('Target').lstrip('/').removeprefix('xl/') for r in ET.fromstring(z.read('xl/_rels/workbook.xml.rels'))}
                title = {link.get(x.get(rel + 'id')): x.get('name') for x in ET.fromstring(z.read('xl/workbook.xml')).iter(n + 'sheet')}
            out = []
            for path in paths:
                rows = []
                for r in ET.fromstring(z.read(path)).iter(n + 'row'):
                    row = []
                    for c in r.iter(n + 'c'):
                        ref, k = re.match(r'[A-Z]+', c.get('r', '')), len(row) + 1
                        if ref:
                            k = 0
                            for ch in ref[0]:
                                k = k * 26 + ord(ch) - 64
                        v = c.find(n + 'v')
                        v = ''.join(t.text or '' for t in c.iter(n + 't')) if c.get('t') == 'inlineStr' else ('' if v is None else v.text or '')
                        row += [''] * (k - len(row))
                        row[k - 1] = shared[int(v)] if c.get('t') == 's' and v else v
                    rows.append(row)
                out.append((title.get(path) or Path(path).stem, rows))
            return out
    except (zipfile.BadZipFile, ET.ParseError, KeyError, IndexError, ValueError):
        raise Bad('엑셀 파일이 깨졌거나 잠겨 있습니다')


def table(rows, need, any_of=()):
    """머리글을 찾아 {항목: 값} 줄로 바꿉니다. 같은 이름의 열이 여럿이면 앞의 것을 씁니다."""
    best = set()
    for i, r in enumerate(rows[:20]):
        head = [re.sub(r'\s+', ' ', str(x)).strip() for x in r]
        ix = {k: next((head.index(a) for a in v if a in head), None) for k, v in NAMES.items()}
        ix = {k: j for k, j in ix.items() if j is not None}
        if set(need) <= set(ix) and (not any_of or set(any_of) & set(ix)):
            body = [{k: str(r[j]).strip() if j < len(r) else '' for k, j in ix.items()} for r in rows[i + 1:] if any(str(x).strip() for x in r)]
            return ix, body
        best = max(best, set(ix) & (set(need) | set(any_of)), key=len)
    raise Bad('열이 모자랍니다: ' + ', '.join(NAMES[k][0] for k in need if k not in best))


def num(x):
    """빈 칸과 '-'는 None. 0은 0입니다."""
    x = str(x).replace(',', '').replace('원', '').strip()
    if x in ('', '-'):
        return None
    try:
        return float(x)
    except ValueError:
        raise Bad(f'숫자가 아닌 값이 있습니다: {x[:12]}')


def day(x):
    x = str(x).strip()
    if not x or x == '-':
        return None
    if re.fullmatch(r'\d{5}(\.\d+)?', x):       # 엑셀 날짜 번호
        return (dt.date(1899, 12, 30) + dt.timedelta(days=int(float(x)))).isoformat()
    m = re.match(r'(\d{4})\D{0,2}(\d{1,2})\D{0,2}(\d{1,2})', x.split('.0')[0] if re.fullmatch(r'\d{8}\.0', x) else x)
    try:
        return dt.date(*map(int, m.groups())).isoformat()
    except (AttributeError, ValueError):
        raise Bad(f'날짜가 아닌 값이 있습니다: {x[:12]}')


oid = lambda x: str(int(float(x))) if re.fullmatch(r'\d+(\.0+)?', str(x)) else re.sub(r'\D', '', str(x)) if re.fullmatch(r'[\d,]+', str(x)) else str(x).strip()
gap = lambda a, b: (dt.date.fromisoformat(b) - dt.date.fromisoformat(a)).days


# ---------- 광고
def placement(x):
    return '비검색' if '비검색' in x or '오디언스' in x or '외부' in x else '검색' if '검색' in x else '비검색'


def words(ix, body):
    """검색어 집계. 원본에 열이 없는지, 열은 있는데 비었는지 구분합니다."""
    k = '검색어' if '검색어' in ix and any(r['검색어'] not in ('', '-') for r in body) else '키워드' if '키워드' in ix else '검색어' if '검색어' in ix else None
    if not k:
        return {'상태': '열 없음', '줄': []}
    cols = [c for c in ('노출', '클릭', '비용', '수1', '액1', '수14', '액14')]
    out, filled, search = {}, 0, 0
    for r in body:
        w, where = r[k], placement(r['지면']) if r.get('지면') else '검색' if r[k] not in ('', '-') else '비검색'
        empty = w in ('', '-')
        search += where == '검색'
        filled += where == '검색' and not empty
        key = (where, '' if where == '비검색' or empty else w)
        v = out.setdefault(key, [None] * len(cols))
        for i, c in enumerate(cols):
            x = num(r[c]) if c in ix else None
            if x is not None:
                v[i] = (v[i] or 0) + x
    return {'상태': '있음' if filled else '값 비어 있음', '열': k, '검색 줄': search, '값 있는 줄': filled, '비용 열': '비용' in ix, '줄': [[*a, *b] for a, b in sorted(out.items(), key=lambda x: -(x[1][2] or x[1][1] or 0))]}


def ads(rows, filename=''):
    base = ('날짜', '집행', '지면', '전환', '노출', '클릭', '비용', '수1', '액1', '수14', '액14')
    try:
        ix, body = table(rows, base)
        daily = True
    except Bad as e:
        try:
            ix, body = table(rows, ('클릭',), ('키워드', '검색어'))
            daily = False
        except Bad:
            raise e
    body = [r for r in body if not daily or r['날짜']]
    if not body:
        raise Bad('자료 줄이 없습니다')
    dates = [day(r['날짜']) for r in body if r.get('날짜')] or [day(x) for x in re.findall(r'20\d{2}[-_.]?\d{2}[-_.]?\d{2}', filename)]
    if not dates:
        raise Bad('기간을 알 수 없습니다. 파일 이름에 시작일과 종료일을 넣어 주세요(예: 20261201_20261231)')
    out = {'유형': '상품광고' if daily else '키워드 전환', '단위': '일별' if daily else '기간 합계', '기간': [min(dates), max(dates)], '키워드': words(ix, body)}
    if daily:
        v = lambda r, c: num(r[c]) or 0
        got = defaultdict(lambda: [0] * 7)
        for r in body:
            x = got[int(day(r['날짜']).replace('-', '')), int(oid(r['집행']) or 0), r['지면'], int(oid(r['전환']) or 0) if r['전환'] not in ('', '-') else 0]
            for i, c in enumerate(('노출', '클릭', '비용', '수1', '액1', '수14', '액14')):
                x[i] += v(r, c)
        out['줄'] = [[*k, *x] for k, x in sorted(got.items())]
    return out


# ---------- 반품·배송
def returns(rows, key=None, orders=None):
    """key: 주문번호를 가리는 비밀 값. orders: {가린 주문번호|옵션: [결제일, 수량]} (이 컴퓨터에만 있음)"""
    try:
        ix, body = table(rows, ('배송완료일', '배송수량'))
        x = defaultdict(int)
        for r in body:
            if r['배송완료일'] and num(r['배송수량']):
                x[day(r['배송완료일']), oid(r.get('옵션', ''))] += int(num(r['배송수량']))
        if not x:
            raise Bad('배송완료일이 있는 줄이 없습니다')
        return {'유형': '배송', '단위': '일별', '기간': [min(x)[0], max(x)[0]], '줄': [[*k, q] for k, q in sorted(x.items())]}
    except Bad as e:
        if '열이 모자랍니다' not in str(e):
            raise
    ix, body = table(rows, ('반품일',))
    unit, seen, out, link, extra = '수량' if '수량' in ix else '건수', set(), defaultdict(lambda: [0, None]), defaultdict(int), {'교환': 0, '진행 중': 0, '원주문 미연결': 0}
    for r in body:
        if not r['반품일']:
            continue
        q = int(num(r['수량']) or 0) if unit == '수량' else 1
        if '교환' in r.get('유형', '') + r.get('상태', '') and '반품' not in r.get('유형', ''):
            extra['교환'] += q
            continue
        if re.search('접수|진행|요청|철회|취소', r.get('상태', '')):
            extra['진행 중'] += q
            continue
        if r.get('접수'):
            mark = (r['접수'], r.get('옵션'), r.get('주문'))
            if mark in seen:
                continue
            seen.add(mark)
        d, o = day(r['반품일']), oid(r.get('옵션', ''))
        v = out[d, o, r.get('사유', '')]
        v[0] += q
        if '손실' in ix and num(r['손실']) is not None:
            v[1] = (v[1] or 0) + num(r['손실'])
        paid = day(r.get('결제일', ''))
        if not paid and r.get('주문') and key and orders:
            paid = (orders.get(hide(key, r['주문'], o)) or [None])[0]
        end = day(r.get('확정일', '')) if r.get('확정일') else None
        if unit == '수량' and paid and end and o and r.get('주문'):
            link[paid, o, max(0, gap(paid, end)), max(0, gap(day(r['배송완료일']), end)) if r.get('배송완료일') else -1, day(r['배송완료일']) if r.get('배송완료일') else ''] += q
        else:
            extra['원주문 미연결'] += q
    if not out:
        raise Bad('확정된 반품 줄이 없습니다')
    has = [x for x in ('사유', '옵션', '주문', '결제일', '확정일', '배송완료일', '손실') if x in ix]
    return {'유형': '반품', '단위': unit, '기간': [min(out)[0], max(out)[0]], '열': has, '줄': [[*k, *v] for k, v in sorted(out.items())], '연결': [[*k, q] for k, q in sorted(link.items())], '따로': extra}


hide = lambda key, order, option: hmac.new(key.encode(), f'{order}|{option}'.encode(), hashlib.sha256).hexdigest()[:24]


# ---------- 정산
def settlement(rows):
    ix, body = table(rows, ('예정일', '확정액'))
    x = {}
    for r in body:
        d, a = day(r['예정일']), num(r['확정액'])
        if d is None or a is None:
            continue
        k = r.get('회차') or d
        if k in x and x[k][1] != d:
            raise Bad(f'지급회차 하나에 지급예정일이 여러 개입니다')
        x.setdefault(k, [k, d, 0])[2] += a
    if not x:
        raise Bad('지급예정일과 확정액이 있는 줄이 없습니다')
    return {'유형': '지급 명세', '단위': '회차', '기간': [min(v[1] for v in x.values()), max(v[1] for v in x.values())], '줄': sorted(x.values(), key=lambda v: v[1])}


# ---------- 직접 채우는 표
def manual(name, rows):
    head = [re.sub(r'\s+', ' ', str(x)).strip() for x in rows[0]] if rows else []
    want = TABLES[name]
    miss = [c for c in want if c not in head]
    if miss:
        raise Bad('열이 모자랍니다: ' + ', '.join(miss))
    out = []
    for n, r in enumerate(rows[1:], 2):
        v = {c: str(r[head.index(c)]).strip() if head.index(c) < len(r) else '' for c in want}
        if not any(v.values()):
            continue
        try:
            for c in want:
                if c in ('수량', '조달일수', '안전일수', '입금액', '금액'):
                    v[c] = num(v[c])
                elif c.endswith('일') or c == '날짜':
                    v[c] = day(v[c])
        except Bad as e:
            raise Bad(f'{n}번째 줄 {c}: {e}')
        if name.startswith('자금'):
            if v['구분'] not in ('기초잔액', '입금', '매입', '광고', '고정비', '기타') or v['날짜'] is None or v['금액'] is None:
                raise Bad(f'{n}번째 줄: 구분(기초잔액·입금·매입·광고·고정비·기타), 날짜, 금액을 확인해 주세요')
            if v['상태'] not in ('', '확정', '가정'):
                raise Bad(f'{n}번째 줄: 상태는 확정이나 가정으로 적어 주세요')
        out.append([v[c] for c in want])
    return out


# ---------- 폴더
def prepare(root):
    for k in KINDS:
        (root / k).mkdir(parents=True, exist_ok=True)
    for p, head in TABLES.items():
        if not (root / p).exists():
            (root / p).write_text(','.join(head) + '\r\n', encoding='utf-8-sig')


def scan(root, known=(), key=None, orders=None):
    """새 파일만 읽습니다. known: 이미 넣은 [표시, 버전]. 돌려주는 값에는 원본이나 주문번호가 없습니다."""
    root, known = Path(root), {tuple(x) for x in known}
    out = {'보고서': [], '표': {}, '결과': []}
    for kind in KINDS:
        for p in sorted((root / kind).glob('*')):
            rel = f'{kind}/{p.name}'
            if p.name.startswith(('~$', '.')) or p.is_dir():
                continue
            try:
                if rel in TABLES:
                    out['표'][rel] = manual(rel, read_sheets(p)[0][1])
                    continue
                if kind in ('발주', '자금'):
                    raise Bad(f'{kind}표.csv에 적어 주세요')
                mark = hashlib.sha256(p.read_bytes()).hexdigest()
                if (mark, VERSION) in known:
                    continue
                last = None
                for title, rows in read_sheets(p):
                    try:
                        got = ads(rows, p.name) if kind == '광고' else settlement(rows) if kind == '정산' else returns(rows, key, orders)
                        break
                    except Bad as e:
                        last = last or e
                else:
                    raise last or Bad('시트가 없습니다')
                out['보고서'].append({'종류': kind, '표시': mark, '버전': VERSION, **got})
            except Bad as e:
                out['결과'].append([kind, p.name if rel in TABLES else p.suffix.lower().lstrip('.') + ' 파일', '넣지 않음', str(e)])
            except OSError:
                out['결과'].append([kind, rel in TABLES and p.name or '파일', '넣지 않음', '다른 프로그램이 쓰고 있어 읽지 못했습니다'])
    return out


def inspect(root):
    """화면에만 보여 주는 점검: 파일마다 시트별 머리글, 자료 줄 수, 검색어 상태"""
    for kind in ('광고', '정산', '반품'):
        for p in sorted((Path(root) / kind).glob('*')):
            if f'{kind}/{p.name}' in TABLES or p.name.startswith(('~$', '.')):
                continue
            yield f'[{kind}] {p.name}'
            try:
                for title, rows in read_sheets(p):
                    head = max(rows[:20], key=lambda r: sum(bool(str(x).strip()) for x in r), default=[])
                    yield f'  시트 {title}: 자료 {max(0, sum(any(str(x).strip() for x in r) for r in rows) - 1):,}줄, 열 ' + ', '.join(str(x).strip() for x in head if str(x).strip())
                    if kind == '광고':
                        try:
                            w = ads(rows, p.name)['키워드']
                            yield f"  검색어: {w['상태']}" + (f" (검색 지면 {w['검색 줄']:,}줄 중 {w['값 있는 줄']:,}줄에 값)" if '검색 줄' in w else '')
                        except Bad as e:
                            yield f'  {e}'
            except Bad as e:
                yield f'  {e}'


# ---------- 합치기 (깃허브에서 실행)
def total(r):
    return round(sum(x[6] for x in r['줄'])) if r['유형'] == '상품광고' else round(sum(x[2] for x in r['줄'])) if r['종류'] == '정산' else None


def merge(s, box):
    """같은 파일은 한 번만, 기간이 겹치는 수정본은 더하지 않고 바꿉니다. 바꿀 범위가 분명하지 않으면 검토 대상으로 둡니다."""
    f = s.setdefault('파일', {'보고서': [], '표': {}, '결과': [], '지난표시': []})
    f['표'].update(box['표'])
    note = []
    for r in box['보고서']:
        name, span = f"{r['종류']} {r['유형']}", '~'.join(r['기간'])
        same = next((x for x in f['보고서'] if x['표시'] == r['표시']), None)
        if same:                    # 읽는 방법만 바뀐 같은 파일: 총액은 두고 검색어만 새로 만듭니다
            if r['버전'] > same['버전']:
                if r['종류'] == '광고':
                    same['키워드'] = r['키워드']
                else:
                    same.update(r)
                same['버전'] = r['버전']
                note.append([r['종류'], name, '다시 읽음', span])
            continue
        if any(x[0] == r['표시'] for x in f['지난표시']):
            continue
        hit = [x for x in f['보고서'] if (x['종류'], x['유형'], x['단위'], x.get('계정')) == (r['종류'], r['유형'], r['단위'], r.get('계정')) and x['기간'][0] <= r['기간'][1] and r['기간'][0] <= x['기간'][1]]
        by_day = r['유형'] == '상품광고'        # 일별 자료는 겹친 날짜만 바꿀 수 있어 바꿀 범위가 분명합니다
        whole = by_day or all(r['기간'][0] <= x['기간'][0] and x['기간'][1] <= r['기간'][1] for x in hit)
        less = hit and not by_day and total(r) is not None and total(r) < sum(total(x) for x in hit) * .95
        if hit and (not whole or less):
            f['지난표시'].append([r['표시'], r['버전']])
            note.append([r['종류'], name, '검토 필요', f'{span}. 이미 넣은 자료와 기간이 겹치는데 ' + ('금액이 더 적습니다' if whole else '일부만 겹칩니다') + '. 겹치는 기간을 모두 담은 파일로 다시 받아 주세요'])
            continue
        if r['유형'] == '상품광고' and not apply_ads(s, r):
            f['지난표시'].append([r['표시'], r['버전']])
            note.append([r['종류'], name, '검토 필요', f'{span}. 같은 날짜의 기존 광고비보다 적어서 넣지 않았습니다'])
            continue
        hit = [x for x in hit if r['기간'][0] <= x['기간'][0] and x['기간'][1] <= r['기간'][1]]
        for x in hit:
            f['지난표시'].append([x['표시'], x['버전']])
        f['보고서'] = [x for x in f['보고서'] if x not in hit] + [{k: v for k, v in r.items() if k != '줄' or r['유형'] != '상품광고'} | ({'합계': total(r)} if total(r) is not None else {})]
        note.append([r['종류'], name, '바꿈' if hit else '넣음', span])
    stamp = box.get('at', '')
    f['결과'] = ([[stamp, *x] for x in note] + [x for x in f['결과'] if x[3] not in ('넣지 않음', '확인 필요')])[:30] + [[stamp, *x] for x in box['결과']]


def apply_ads(s, r):
    """일별 상품광고를 기준 광고비에 넣습니다. 같은 날짜는 바꾸고 더하지 않습니다."""
    days = {x[0] for x in r['줄']}
    lo, hi = min(days), max(days)
    film = [x for x in r['줄'] if str(x[1]) in s['옵션']]
    old, every = sum(x[6] for x in s['광고'] if lo <= x[0] <= hi), sum(x[2] for x in s.get('광고전체', []) if str(lo) <= x[0] <= str(hi))
    if sum(x[6] for x in film) < old * .95 or sum(x[6] for x in r['줄']) < every * .95:
        return False
    whole = defaultdict(lambda: [0] * 4)
    for x in r['줄']:
        name = s['상품명'].get(str(x[1]), '')
        v = whole[str(x[0]), s['사업']['브랜드'].get(name.split(' ')[0], name.split(' ')[0]) or '그 밖']
        for i, j in enumerate((6, 10, 5, 4)):
            v[i] += x[j]
    s['광고'] = sorted([x for x in s['광고'] if not lo <= x[0] <= hi] + film)
    s['광고전체'] = sorted([x for x in s.get('광고전체', []) if not str(lo) <= x[0] <= str(hi)] + [[*k, *map(round, v)] for k, v in whole.items()])
    return True
