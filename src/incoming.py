"""검증된 입고 전량 스냅샷. 발주/출고 행 식별자는 맥에만 둔다."""
import datetime as dt
import json
import re
from collections import Counter
from datetime import date
from pathlib import Path

LATE = 14                   # 도착 예정일이 이보다 오래 지난 요청은 들어올 물량으로 보지 않습니다
HAND = 'CN발주표.csv'       # CN 파일을 읽지 못할 때 직접 적는 표
HEAD = ['발주번호', '상품명', '옵션ID', '주문수량', '출고수량', '제외수량', '세트개수', '상태']
COLS = {
    'wing': {'option': ['옵션 ID', '옵션ID'], 'req': ['입고요청 ID', '입고요청ID'], 'eta': ['입고일 (EDD)', '입고일(EDD)'], 'want': ['입고요청수량', '입고요청 수량'], 'got': ['센터입고수량', '센터입고 수량'],
             'name': ['등록상품명，옵션명', '등록상품명,옵션명', '등록상품명, 옵션명', '등록상품명']},
    'cn': {'po': ['발주번호', '주문번호', '주문서번호', '발주 번호', '주문 번호'], 'name': ['상품명', '품명', '상품', '제품명'], 'opt': ['옵션', '옵션명', '규격'], 'option': ['옵션ID', '옵션 ID', '쿠팡 옵션ID', '쿠팡 옵션 ID'],
           'want': ['주문수량', '주문 수량', '발주수량', '발주 수량'], 'got': ['출고수량', '출고 수량', '발송수량', '발송 수량', '출고완료수량'], 'cut': ['제외수량', '취소수량', '취소 수량'], 'pack': ['세트개수'], 'state': ['상태', '주문상태', '진행상태', '발주상태']},
}
MUST = {'wing': ('option', 'req', 'eta', 'want', 'got'), 'cn': ('po', 'name', 'want', 'got')}


def reconcile(data):
    day = date.fromisoformat(data["day"]).isoformat()
    seen = set()

    def amount(n):
        if type(n) is not int or n < 0:
            raise ValueError("수량 오류")
        return n

    def lines(kind, fields):
        rows = data[kind]
        if not isinstance(rows, list):
            raise ValueError("전체 목록 필요")
        for row in rows:
            key = kind, str(row["id"]).strip()
            if not key[1] or key in seen:
                raise ValueError("행 ID 중복")
            seen.add(key)
            if row["active"] is False:
                continue
            if row["active"] is not True:
                raise ValueError("주문 포함 여부 확인")
            q, sent, removed, pack = (amount(row[k]) for k in fields)
            if not pack or q < sent + removed or (q-sent-removed) % pack:
                raise ValueError("출고·제외·판매 단위 확인")
            rest = (q-sent-removed)//pack
            if rest:
                yield [str(row.get("option") or ""), str(row["name"])[:100], rest,
                       date.fromisoformat(row["eta"]).isoformat() if kind == "wing" and row.get("eta") else None]

    result = {"day": day}
    for kind, fields in [("cn", ("ordered","shipped","excluded","pack")),
                         ("wing", ("requested","received","cancelled","pack"))]:
        result[kind] = list(lines(kind, fields))
        if sum(r[2] for r in result[kind]) != amount(data[kind+"Total"]):
            raise ValueError("원본 합계 불일치")
    return result


def read(path):
    return reconcile(json.loads(path.read_text(encoding="utf-8-sig")))


# ---------- 입고 폴더에 넣은 WING·CN 파일
def rows_of(rows, kind):
    """머리글을 찾아 항목별 줄로 바꿉니다. 맞지 않으면 모자란 열 이름을 돌려줍니다."""
    best = None
    for i, r in enumerate(rows[:20]):
        head = [re.sub(r'\s+', ' ', str(x)).strip() for x in r]
        ix = {k: next((head.index(a) for a in v if a in head), None) for k, v in COLS[kind].items()}
        miss = [COLS[kind][k][0] for k in MUST[kind] if ix[k] is None]
        if not miss:
            return [{k: str(r[j]).strip() if j is not None and j < len(r) else '' for k, j in ix.items()} for r in rows[i + 1:] if any(str(x).strip() for x in r)], []
        if best is None or len(miss) < len(best):
            best = miss
    return None, best or []


def count(x):
    import files
    n = files.num(x)
    if n is not None and (n < 0 or n != int(n)):
        raise files.Bad(f'수량이 아닌 값이 있습니다: {str(x)[:12]}')
    return int(n or 0)


def wing_rows(body, seen):
    """센터에 아직 들어가지 않은 수량. 90% 넘게 들어간 요청의 나머지는 분실·파손으로 보고 뺍니다."""
    import files
    out, old = {}, 0
    for r in body:
        o, want, got, eta = files.oid(r['option']), count(r['want']), count(r['got']), files.day(r['eta'])
        if not o.isdigit():
            continue
        key, rest = (files.oid(r['req']), o), want - got
        if rest <= 0 or got >= want * .9:
            out[key] = None
        elif eta and (seen - date.fromisoformat(eta)).days > LATE:
            out[key], old = None, old + rest
        else:
            out[key] = [o, r['name'][:100], (out.get(key) or [0, 0, 0])[2] + rest, eta]
    return out, old


def cn_rows(body):
    """CN에서 아직 나오지 않은 수량, 판매 단위."""
    import files
    import rocket
    out = {}
    for r in body:
        name = r['name'] + (', ' + r['opt'] if r['opt'] and r['opt'] not in r['name'] else '')
        rest = count(r['want']) - count(r['got']) - count(r['cut'])
        L = out.setdefault(r['po'], [])
        if rest <= 0 or re.search('취소|캔슬|견적', r['state']):
            continue
        pack = count(r['pack'])
        q = rest // pack if pack else rocket.sets(name, rest, True)[0]
        if q:
            o = files.oid(r['option'])
            L.append([o if o.isdigit() else '', name[:100], q, None])
    return out


def folder(root, today):
    """입고 폴더에서 종류마다 가장 최근 날짜에 받은 파일만 씁니다. (자료, [[이름, 까닭]])"""
    import files
    root = Path(root) / '입고'
    root.mkdir(parents=True, exist_ok=True)
    if not (root / HAND).exists():
        (root / HAND).write_text(','.join(HEAD) + '\r\n', encoding='utf-8-sig')
    got, note = {'wing': [], 'cn': []}, []
    for p in sorted(root.glob('*')):
        if p.is_dir() or p.name.startswith(('~$', '.')):
            continue
        name = p.name if p.name == HAND else p.suffix.lower().lstrip('.') + ' 파일'
        try:
            at = p.stat().st_mtime
            seen = min(dt.datetime.fromtimestamp(at, dt.timezone(dt.timedelta(hours=9))).date(), today)
            miss = []
            for _, rows in files.read_sheets(p):
                kind, body = next(((k, b) for k in COLS for b in [rows_of(rows, k)[0]] if b is not None), (None, None))
                if kind:
                    break
                miss.append(min((rows_of(rows, k)[1] for k in COLS), key=len))
            if not kind:
                raise files.Bad('WING 입고 파일이나 CN 발주 파일이 아닙니다. 모자란 열: ' + ', '.join(min(miss, key=len, default=[])))
            if not body and p.name == HAND:
                continue
            got[kind].append((seen, at, *(wing_rows(body, seen) if kind == 'wing' else (cn_rows(body), 0))))
        except files.Bad as e:
            note.append([name, str(e)])
        except OSError:
            note.append([name, '다른 프로그램이 쓰고 있어 읽지 못했습니다'])
    out = {'day': '', 'at': {}, 'wing': [], 'cn': []}
    for kind, L in got.items():
        if not L:
            continue
        last, all_ = max(x[0] for x in L), {}
        for _, _, part, old in sorted((x for x in L if x[0] == last), key=lambda x: x[1]):
            all_.update(part)
            if old:
                note.append(['WING 입고 파일', f'도착 예정일이 {LATE}일 넘게 지난 {old:,}개는 들어올 물량에서 뺐습니다'])
        out['at'][kind], out['day'] = last.isoformat(), max(out['day'], last.isoformat())
        out[kind] = [v for v in all_.values() if v] if kind == 'wing' else [r for v in all_.values() for r in v]
    return (out if out['at'] else None), note


def settle(snap, s):
    """파일을 받은 뒤 바뀐 것을 맞춥니다: 이름으로 옵션 찾기, 그새 들어온 물량 빼기, CN과 쿠팡에 함께 있는 물량은 한 번만 세기."""
    clean = lambda x: re.sub(r'[\s,，]+', '', x)
    names, twice = {}, set()
    for o, n in s.get('상품명', {}).items():
        k = clean(n or '')
        twice |= {k} if names.get(k, o) != o else set()
        names[k] = o
    for k in twice:
        del names[k]
    names.update({clean(r[1]): r[0] for r in s.get('로켓', {}).get('발주', {}).get('대기', []) if r[0] and r[5]})
    cn = [[r[0] or names.get(clean(r[1])) or names.get(clean(r[1][:60])) or '', *r[1:]] for r in snap['cn']]
    wing, h = [list(r) for r in sorted(snap['wing'], key=lambda r: r[3] or '9')], s.get('재고기록', {})
    if wing:
        since = snap['at']['wing']
        days, sold = sorted(d for d in h if d >= since), Counter()
        for r in s.get('원장', []):
            sold[str(r[1]), dt.datetime.fromtimestamp(r[0] / 1000, dt.timezone(dt.timedelta(hours=9))).date().isoformat()] += r[2]
        for o in {r[0] for r in wing}:
            open_ = [r for r in wing if r[0] == o]
            least, came = min(5, sum(r[2] for r in open_)), 0
            for a, b in zip(days, days[1:]):
                if o in h[a] and o in h[b] and None not in (h[a][o][0], h[b][o][0]):
                    up = h[b][o][0] - h[a][o][0] + sold[o, b]
                    came += up if up >= least else 0        # 한두 개 늘어난 것은 반품으로 봅니다
            for r in open_:
                cut = min(came, r[2])
                r[2], came = r[2] - cut, came - cut
        wing = [r for r in wing if r[2]]
    left = Counter()
    for r in wing:
        left[r[0]] += r[2]
    for r in cn:
        cut = min(left[r[0]], r[2]) if r[0] else 0
        r[2] -= cut
        left[r[0]] -= cut
    return {**snap, 'cn': [r for r in cn if r[2]], 'wing': wing}


def project(snapshot, side, day, s=None):
    if snapshot.get('at'):
        snapshot = settle(snapshot, s or {})
    out = {"day": snapshot["day"], "cn": [], "wing": []}
    if snapshot.get('at'):
        out['at'] = {k: day(v) for k, v in snapshot['at'].items()}
    for kind in ("cn", "wing"):
        for option, name, qty, eta in snapshot[kind]:
            idx = side.get(option) if option else None
            out[kind].append([idx, name, qty, day(eta) if eta else None])
    return out
