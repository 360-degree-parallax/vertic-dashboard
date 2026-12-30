"""쿠팡 판매·재고와 원가 시트를 읽어 대시보드 자료를 계산합니다. 쿠팡에는 조회 요청만 보냅니다."""
import csv, datetime as dt, gzip, hashlib, hmac, io, json, math, os, re, time
import urllib.error, urllib.parse, urllib.request
from collections import defaultdict
from pathlib import Path

API = os.environ.get('VERTIC_API', 'https://api-gateway.coupang.com')
GAP = float(os.environ.get('VERTIC_GAP', '1.3'))
KST = dt.timezone(dt.timedelta(hours=9))
now = lambda: dt.datetime.now(KST)
D = dt.date.fromisoformat


class Stop(Exception):
    pass


# ---------- 쿠팡 API
def authorization(keys, method, path, query, stamp=None):
    stamp = stamp or dt.datetime.now(dt.timezone.utc).strftime('%y%m%dT%H%M%SZ')
    sig = hmac.new(keys['secret'].encode(), (stamp + method + path + query).encode(), hashlib.sha256).hexdigest()
    return f"CEA algorithm=HmacSHA256, access-key={keys['access']}, signed-date={stamp}, signature={sig}"


def call(keys, path, params, any_list=False, shape='list'):
    query = urllib.parse.urlencode(params)
    for n in range(5):
        req = urllib.request.Request(API + path + ('?' + query if query else ''), headers={
            'Authorization': authorization(keys, 'GET', path, query), 'X-Requested-By': keys['vendor'],
            'Content-Type': 'application/json', 'X-EXTENDED-TIMEOUT': '90000'})
        try:
            with urllib.request.urlopen(req, timeout=100) as r:
                body = json.loads(r.read().decode())
            if any_list and isinstance(body, list):     # 지급내역은 목록을 바로 줄 때가 있습니다
                body = {'data': body}
            if str(body.get('code', 'SUCCESS')) not in ('SUCCESS', '200') or shape == 'list' and not isinstance(body.get('data'), list):
                raise Stop(f"쿠팡 응답 오류: {body.get('code')} {str(body.get('message'))[:200]}")
            return body
        except urllib.error.HTTPError as e:
            raw = e.read()
            if raw[:2] == b'\x1f\x8b':       # 쿠팡은 오류 안내를 압축해서 보낼 때가 있습니다
                raw = gzip.decompress(raw)
            text = raw.decode(errors='replace')[:300]
            if e.code != 429 and e.code < 500:
                hint = ' WING의 API 키와 등록한 IP 주소를 확인해 주세요.' if e.code in (401, 403) else ''
                raise Stop(f'쿠팡이 요청을 거절했습니다(HTTP {e.code}).{hint} {text}')
            err = f'HTTP {e.code}'
        except (urllib.error.URLError, TimeoutError, ConnectionError, ValueError) as e:
            err = str(e)
        time.sleep((n + 1) * GAP)
    raise Stop(f'쿠팡에 연결하지 못했습니다: {err}')


def pages(keys, name, params):
    path = f"/v2/providers/rg_open_api/apis/api/v1/vendors/{keys['vendor']}/rg/{name}"
    token, seen, rows = None, set(), []
    while True:
        body = call(keys, path, {**params, **({'nextToken': token} if token else {})})
        rows += body['data']
        token = body.get('nextToken')
        if not token:
            return rows
        if token in seen or len(seen) > 500:
            raise Stop('쿠팡 목록을 끝까지 받지 못했습니다.')
        seen.add(token)
        time.sleep(GAP)


def money(x):
    if isinstance(x, dict):
        x = x.get('units', x.get('amount'))
    return int(float(str(x).replace(',', '')))


def sales_range(s, today):
    """다시 받아야 할 판매 기간. 최근 3일은 늦게 들어온 주문 때문에 매번 다시 받습니다."""
    done = D(s.get('판매기준일') or max(r[0] for r in s['판매']))
    start = max(D(s['기존자료끝']) + dt.timedelta(days=1), min(done + dt.timedelta(days=1), today - dt.timedelta(days=3)))
    return start if '대조' in s else D(s['대조시작'])


def fetch_orders(keys, start, end, keep=None):
    """쿠팡에서 결제일 start~end 주문을 받아 계산에 필요한 값만 남깁니다."""
    out, a = {}, start
    while a <= end:
        b = min(a + dt.timedelta(days=27), end)
        # 쿠팡은 날짜를 세계 표준시로 자르므로 앞뒤로 하루씩 넉넉하게 받고 결제 시각으로 다시 거릅니다
        for o in pages(keys, 'orders', {'paidDateFrom': f'{a - dt.timedelta(days=1):%Y%m%d}', 'paidDateTo': f'{b + dt.timedelta(days=1):%Y%m%d}'}):
            if keep:                    # 주문번호는 수집하는 컴퓨터 안에서만 씁니다
                keep(o)
            out[o['orderId']] = [int(o['paidAt']), [[str(i['vendorItemId']), str(i.get('productName')), int(i['salesQuantity']), money(i['unitSalesPrice'])] for i in o.get('orderItems') or []]]
        a = b + dt.timedelta(days=1)
        time.sleep(GAP)
    return list(out.values())


def fetch_past(keys, first, floor=730, quiet=3):
    """first 날까지의 주문을 28일씩 거슬러 받습니다. 석 달 가까이 주문이 없으면 첫 판매보다 앞이라고 보고 멈춥니다."""
    out, b, none, end = [], first, 0, True
    while none < quiet and (first - b).days < floor:
        a = b - dt.timedelta(days=27)
        try:
            got = fetch_orders(keys, a, b)
        except Stop as e:
            if 'HTTP 400' not in str(e) or not out:     # 쿠팡이 더 옛 날짜를 받지 않으면 거기까지 씁니다
                raise
            end = False
            break
        lo = int(dt.datetime.combine(a, dt.time(), KST).timestamp() * 1000)
        got = [r for r in got if r[0] >= lo]
        out += got
        none = 0 if got else none + 1
        b = a - dt.timedelta(days=1)
    return {'판매': out, '끝까지': '첫 판매' if end else b.isoformat()}


def fetch_stock(keys):
    out = {}
    for r in pages(keys, 'inventory/summaries', {}):
        q = (r.get('inventoryDetails') or {}).get('totalOrderableQuantity')
        if q is not None:           # 값이 없는 옵션은 0개로 바꾸지 않고 뺍니다. 명시적인 0만 품절입니다
            out[str(r['vendorItemId'])] = [int(q), int((r.get('salesCountMap') or {}).get('SALES_COUNT_LAST_THIRTY_DAYS') or 0)]
    return out


def orders(rows, start, end, options):
    """결제일(한국 시간) start~end의 필름 판매. {날짜: {옵션: [수량, 금액]}}, 연결 안 된 필름 옵션"""
    out, new = defaultdict(lambda: defaultdict(lambda: [0, 0])), {}
    for paid, items in rows:
        day = dt.datetime.fromtimestamp(paid / 1000, KST).date()
        if not start <= day <= end:
            continue
        for oid, name, q, price in items:
            if oid in options:
                x = out[day.isoformat()][oid]
                x[0] += q
                x[1] += q * price
            elif '사생활' in name and '노트북' in name:
                new[oid] = name
    return out, new


# ---------- 갱신
def refresh_sales(s, box):
    """box: 컴퓨터가 보낸 묶음. 날짜는 묶음을 만든 시각을 기준으로 셉니다."""
    if box.get('판매') is None:
        raise Stop(box['오류']['판매'])
    SEED_END, CHECK_FROM = s['기존자료끝'], s['대조시작']     # SEED_END까지는 기존 판매 자료를 그대로 둡니다
    today = box['at'].date()
    yday = today - dt.timedelta(days=1)
    if max(D(SEED_END) + dt.timedelta(days=1), D(box['시작'])) > D(s['판매기준일']) + dt.timedelta(days=1):
        raise Stop('받은 판매 자료 사이에 빠진 날짜가 있어 넣지 않았습니다. 다음 수집 때 다시 맞춥니다.')
    merge_ledger(s, box)
    got, new = orders([[r[0], [[r[1], s['상품명'].get(r[1], ''), r[2], r[3] / r[2]]]] for r in s['원장'] if r[2]], D(SEED_END) + dt.timedelta(days=1), today, s['옵션'])
    hi = yday.isoformat()
    kept = [r for r in s['판매'] if r[0] <= SEED_END]
    fresh = [[d, int(o), v[0], v[1]] for d, x in sorted(got.items()) if d <= hi for o, v in x.items()]
    s['판매'], s['판매기준일'], s['새옵션'] = kept + fresh, hi, new
    t = got.get(today.isoformat(), {})
    s['오늘'] = [today.isoformat(), sum(v[0] for v in t.values()), sum(v[1] for v in t.values())]


def hourly(lines):
    """(결제 시각, 주문 안 순서, 옵션, 수량, 금액)을 시간별로 더합니다. 주문 수는 첫 상품에 한 번만 셉니다."""
    x = defaultdict(lambda: [0, 0, 0])
    for paid, i, oid, q, amount in lines:
        v = x[paid // 3600000 * 3600000, oid]
        v[0] += q
        v[1] += amount
        v[2] += i == 0
    return [[*k, *v] for k, v in sorted(x.items())]


def merge_ledger(s, box):
    """전체 상품 판매를 [시간, 옵션 ID, 수량, 금액, 주문 수]로 묶어 쌓습니다. 주문 한 건씩은 남기지 않습니다.
    이번에 받은 기간만 새 자료로 바꿉니다.
    쿠팡은 날짜를 세계 표준시로 자르므로 '시작시각'이 없는 묶음은 첫날 오전 9시부터만 온전합니다."""
    first = dt.datetime.combine(D(box['시작']), dt.time(9), KST)
    lo, hi = box.get('시작시각') or int(first.timestamp() * 1000), int(box['at'].timestamp() * 1000)
    fresh = hourly((paid, i, oid, q, q * price) for paid, items in box['판매'] if paid >= lo for i, (oid, _, q, price) in enumerate(items))
    old = [r for r in s['원장'] if lo <= r[0] <= hi]
    if sum(r[4] for r in fresh) < sum(r[4] for r in old) * .7:
        raise Stop('이미 받은 기간의 주문이 크게 줄어서 기존 자료를 지키고 멈췄습니다.')
    s['원장'] = sorted([r for r in s['원장'] if not lo <= r[0] <= hi] + fresh)
    s['상품명'].update({oid: name for _, items in box['판매'] for oid, name, *_ in items if name != 'None'})


def refresh_stock(s, box):
    if box.get('재고') is None:
        raise Stop(box['오류']['재고'])
    got = box['재고']
    known = [o for o in s['옵션'] if o in got]
    if len(known) < len(s['옵션']) / 2:
        raise Stop(f"재고 목록에 필름 옵션이 {len(known)}개뿐이라 기존 자료를 지키고 멈췄습니다.")
    yday = box['at'].date() - dt.timedelta(days=1)
    week = defaultdict(int)
    for d, o, q, _ in s['판매']:
        if D(d) > yday - dt.timedelta(days=7):
            week[str(o)] += q
    new = {}
    for o in s['옵션']:
        old = s['재고']['옵션'].get(o, [0, 0, 0])
        q, m = got.get(o) or [old[0], old[2]]       # 응답에 없는 옵션은 품절로 보지 않고 지난 값을 둡니다
        new[o] = [q, week[o] if s['판매기준일'] == yday.isoformat() else m * 7 / 30, m]
    s.setdefault('재고기록', {})[box['at'].date().isoformat()] = got        # 0개도 그대로 남겨 '확인 안 됨'과 구분합니다
    s['재고'] = {'일시': box['at'].date().isoformat(), '옵션': new}


CNY = 400       # 원가 = 위안화 × 400원. 운송비와 관세까지 넣은 어림값입니다


def landed(yuan, won):
    """정리본의 위안화 칸이 있으면 위안화 × 400, 비어 있으면 적힌 원가"""
    y = re.fullmatch(r'\D*(\d+(?:\.\d+)?)\D*', yuan.replace(',', ''))
    return round(float(y[1]) * CNY, 1) if y and float(y[1]) > 0 else won


def refresh_cost(s, _):
    try:
        with urllib.request.urlopen(s['원가시트'], timeout=60) as r:
            rows = list(csv.reader(io.StringIO(r.read().decode('utf-8-sig'))))
    except (OSError, csv.Error):
        raise Stop('마진계산기 시트에 접속하지 못해 이전 원가를 쓰고 있습니다. 인터넷 연결과 시트 공유 설정을 확인해 주세요.')
    from business import read_master
    read_master(s, rows)
    norm = lambda x: re.sub(r'\s+', ' ', x).strip()
    head = next((r for r in rows[:10] if '원가' in map(norm, r) and '그로스 수수료' in map(norm, r)), None)
    if not head:
        raise Stop('마진계산기 시트를 읽지 못했습니다. 공유 설정이나 열 이름을 확인해 주세요.')
    col = {norm(c): i for i, c in reversed(list(enumerate(head)))}
    num = lambda x: float(re.sub(r'[^\d.\-]', '', x))
    found = defaultdict(list)
    for r in rows:
        if len(r) > col['판매가']:
            for name in {norm(x) for x in r[:col['원가']]} - {''}:       # 상품명 열은 머리글과 어긋나 있어 앞쪽 칸 전체에서 찾습니다
                found[name].append(r)
    new, bad = {}, []
    for p in s['규격']:
        try:
            [r] = found[p['계산기이름']]
            v = {'원가': landed(r[col['위안화']] if '위안화' in col else '', num(r[col['원가']])), '그로스비': num(r[col['그로스 수수료']]), '계산판매가': num(r[col['판매가']]),
                 '수수료율': round(num(r[col['판매 수수료']]) / 100, 5)}
            assert 0 < v['원가'] < 100000 and 0 < v['그로스비'] < 50000 and 0 < v['계산판매가'] and 0 < v['수수료율'] < .3
            new[p['코드']] = v
        except (ValueError, AssertionError):
            bad.append(p['규격'])
    for p in s['규격']:
        p.update(new.get(p['코드'], {}))
    if bad:
        raise Stop(f"{', '.join(bad)} 원가를 읽지 못해 이전 값을 쓰고 있습니다.")


def refresh_ads(s, folder):
    """저장소에 올린 잠근 광고 보고서. 컴퓨터 폴더에 넣은 파일과 같은 규칙으로 합칩니다."""
    import files
    got, bad = [], []
    for p in sorted((p for p in Path(folder).iterdir() if p.suffix in ('.xlsx', '.csv')), key=lambda p: p.name):
        mark = hashlib.sha256(p.read_bytes()).hexdigest()
        have = next((x for x in s.get('파일', {}).get('보고서', []) if x['표시'] == mark), None)
        if have and have['버전'] >= files.VERSION or any(x[0] == mark for x in s.get('파일', {}).get('지난표시', [])):
            continue
        r = None
        for _, rows in _sheets(files, p, bad):
            try:
                r = files.ads(rows, p.name)
                break
            except files.Bad:
                pass
        if r:
            got.append({'종류': '광고', '표시': mark, '버전': files.VERSION, **r})
        elif p.name not in bad:
            bad.append(p.name)
    if got:
        files.merge(s, {'보고서': got, '표': {}, '결과': s.get('파일', {}).get('결과', []) and [x[1:] for x in s['파일']['결과'] if x[3] == '넣지 않음'], 'at': now().isoformat(timespec='minutes')})
    if bad:
        raise Stop(f"{', '.join(bad)}은 광고 보고서 형식이 아니라 넣지 않았습니다.")


def _sheets(files, p, bad):
    try:
        return files.read_sheets(p)
    except files.Bad:
        bad.append(p.name)
        return []


def refresh_files(s, box):
    import files
    files.merge(s, {**box['파일'], 'at': box['at'].isoformat(timespec='minutes')})
    if box.get('정산확인'):
        s.setdefault('정산확인', {}).update(box['정산확인'])


def settlement_check(keys, month, mine):
    """정산 API가 로켓그로스를 주는지 건수로만 확인합니다. mine: 그 기간 로켓그로스 주문번호인지 답하는 함수"""
    first = D(month + '-01')
    last = (first + dt.timedelta(days=32)).replace(day=1) - dt.timedelta(days=1)
    out = {'달': month, '확인': now().isoformat(timespec='minutes')}

    def ask(path, params):
        rows, token, seen = [], '', set()
        while True:
            body = call(keys, path, {**params, 'token': token}) if 'maxPerPage' in params else call(keys, path, params, any_list=True)
            rows += body['data']
            token = body.get('nextToken') or ''
            if 'maxPerPage' not in params or not body.get('hasNext'):
                return rows, True
            if not token or token in seen or len(seen) > 500:
                return rows, False
            seen.add(token)
            time.sleep(GAP)
    for name, path, params in (
            ('매출내역', '/v2/providers/openapi/apis/api/v1/revenue-history', {'vendorId': keys['vendor'], 'recognitionDateFrom': first.isoformat(), 'recognitionDateTo': last.isoformat(), 'maxPerPage': 50}),
            ('지급내역', '/v2/providers/marketplace_openapi/apis/api/v1/settlement-histories', {'revenueRecognitionYearMonth': month})):
        try:
            rows, done = ask(path, params)
            r = {'응답': '정상', '끝까지 받음': done, '원본': len(rows)}
            if name == '매출내역':
                keep = [x for x in rows if x.get('orderId') and first.isoformat() <= str(x.get('recognitionDate', first))[:10] <= last.isoformat()]
                r.update({'필터 후': len(keep), '로켓그로스 일치': sum(mine(x['orderId']) for x in keep)})
            else:
                keep = [x for x in rows if str(x.get('revenueRecognitionYearMonth', month)) == month]
                r.update({'필터 후': len(keep), '로켓그로스 일치': None})       # 지급내역에는 주문번호가 없어 배송 방식을 가릴 수 없습니다
                pay = defaultdict(int)      # 예금주·은행·계좌번호는 여기서 버립니다
                for x in keep:
                    pay[{'DONE': '지급 완료', 'SUBJECT': '지급 예정'}.get(x.get('status'), '상태 모름'), str(x.get('settlementDate', ''))[:10]] += money(x.get('finalAmount') or 0)
                r['지급'] = [[*k, v] for k, v in sorted(pay.items(), key=lambda v: v[0][1])]
            out[name] = r
        except Stop as e:
            code = re.search(r'HTTP (\d+)', str(e))
            out[name] = {'응답': code[0] if code else '실패', '끝까지 받음': False, '원본': None, '필터 후': None, '로켓그로스 일치': None}
    return out


def old_names(s, box):
    """지금은 팔지 않는 상품의 이름을 지난 주문에서 채웁니다. 이미 아는 이름은 바꾸지 않습니다."""
    for _, items in ((box or {}).get('지난') or {}).get('판매', []):
        for oid, name, *_ in items:
            if name not in ('None', '') and not s['상품명'].get(oid):
                s['상품명'][oid] = name


def refresh_more(s, box):
    import coupang
    coupang.merge(s, box['더'], box['at'].isoformat(timespec='minutes'))


def refresh_past(s, box):
    """수집을 시작하기 전의 주문을 첫 판매일까지 한 번만 앞에 붙입니다."""
    x = box['지난']
    first = min(r[0] for r in s['원장'])
    cut = int(dt.datetime.combine(dt.datetime.fromtimestamp(first / 1000, KST).date() + dt.timedelta(days=1), dt.time(), KST).timestamp() * 1000)
    fresh = hourly((paid, i, oid, q, q * price) for paid, items in x['판매'] if paid < cut for i, (oid, _, q, price) in enumerate(items))
    old = [r for r in s['원장'] if r[0] < cut]
    if not fresh or sum(r[4] for r in fresh) < sum(r[4] for r in old) * .7:
        raise Stop('지난 주문이 이미 가진 자료보다 적어 넣지 않았습니다.')
    s['원장'] = sorted(fresh + [r for r in s['원장'] if r[0] >= cut])
    s['지난끝'] = x['끝까지']


def refresh_book(s, _):
    import book
    book.refresh_book(s, _)


def refresh(s, folder, box):
    s.setdefault('판매기준일', max(r[0] for r in s['판매']))
    old, s['오류'] = s.get('오류', {}), {}
    old_names(s, box)
    steps = [('원가 시트 확인', refresh_cost, None), ('운영 시트 확인', refresh_book, None), ('광고 보고서 확인', refresh_ads, folder)]
    names = ('쿠팡 판매 수집 확인', '쿠팡 재고 수집 확인')
    if box and box['at'].isoformat() > s.get('수집', ''):
        s['수집'] = box['at'].isoformat()
        steps += [(names[0], refresh_sales, box), (names[1], refresh_stock, box)]
        if box.get('incoming') and box['incoming']['day'] >= s.get('incoming', {}).get('day', ''):
            s['incoming'] = box['incoming']
        if box.get('파일'):
            steps.insert(1, ('컴퓨터 자료 폴더 확인', refresh_files, box))
        if box.get('더'):
            steps.insert(1, ('판매가·쿠폰·지급·문의 확인', refresh_more, box))
        if box.get('지난') and not s.get('지난끝'):
            steps.insert(-2, ('지난 주문 확인', refresh_past, box))
    elif s.get('수집'):         # 새로 온 자료가 없으면 지난 수집의 문제를 그대로 보여 줍니다
        s['오류'] = {k: v for k, v in old.items() if k in names}
    for title, f, arg in steps:
        trial = json.loads(json.dumps(s))
        try:
            f(trial, arg)
        except Stop as e:
            s['오류'][title] = str(e)
            if f not in (refresh_cost, refresh_ads):
                continue        # 판매·재고는 끝까지 받지 못하면 통째로 버립니다
        except Exception as e:
            s['오류'][title] = f'예상과 다른 자료를 받았습니다({type(e).__name__}: {e}).'
            continue
        trial['오류'] = s['오류']
        s = trial
        if f in (refresh_sales, refresh_stock):     # 실패하면 마지막으로 성공한 시각이 그대로 남습니다
            s.setdefault('성공', {})['판매' if f is refresh_sales else '재고'] = box['at'].isoformat(timespec='seconds')
    t = now()
    s['갱신'] = f'{t.month}월 {t.day}일 {t:%H:%M}'
    return s


# ---------- 계산
def compute(s, today):
    c = s['설정']
    vat, win = 1 + c['부가세'], c['분석 기간']
    sd = D(s.get('판매기준일') or max(r[0] for r in s['판매']))
    x = max(r[0] for r in s['광고'])
    ad = dt.date(x // 10000, x // 100 % 100, x % 100)
    idt = D(s['재고']['일시'])
    opt, sp = s['옵션'], s['규격']
    ago = lambda d, n: (d - dt.timedelta(days=n)).isoformat()
    up = lambda v, n=0: math.ceil(round(v * 10 ** n, 9)) / 10 ** n
    won = lambda v: f'{math.floor(v + .5):,}'
    ret = defaultdict(lambda: [0, 0])
    for _, k, n, r in s['반품']:
        ret[k][0] += n
        ret[k][1] += r
    rate = sum(v[1] for v in ret.values()) / sum(v[0] for v in ret.values())

    def total(lo, hi, spec=None):      # lo < 날짜 <= hi
        rs = [r for r in s['판매'] if lo < r[0] <= hi and (spec is None or opt[str(r[1])] == spec)]
        return [sum(r[2] for r in rs), sum(r[3] for r in rs)]
    e = sd.isoformat()
    cur, prev = total(ago(sd, win), e), total(ago(sd, 2 * win), ago(sd, win))
    asp = cur[1] / cur[0] if cur[0] else 0
    st = {**c, '판매 기준일': e, '광고 기준일': ad.isoformat(), '재고 기준일': idt.isoformat(), '오늘': today.isoformat(), '반품·취소율': rate, '현재 평균 판매가': asp}

    spec, stock, unit, left = [], [], {}, {}
    for p in sp:
        k, price = p['코드'], p['계산판매가']
        fee, ship, cost = price * p['수수료율'] * vat, p['그로스비'] * vat, p['원가']
        g = price - fee - ship - cost
        unit[k] = g * (1 - rate) - rate * c['반품 1건당 추가 손실']
        nv = p['네이버가']
        nc = cost + c['네이버 배송비 가정'] + c['네이버 포장비 가정'] + nv * c['네이버 수수료 가정'] if nv else None
        spec.append([k, p['기기'], p['규격'], p['실측'], p['등록가'], price, fee, ship, cost, g, g / price, '광고 불가' if g <= 0 else price * vat / g, unit[k],
                     total(ago(sd, win), e, k)[0], None] + ([nv, nc, nv - nc, (nv - nc) / nv, nv / (nv - nc)] if nv else ['미판매'] + [None] * 4))
        q, w, m = (sum(v[i] for o, v in s['재고']['옵션'].items() if opt[o] == k) for i in range(3))
        h = .6 * w / 7 + .4 * m / 30
        d = max(0, q / h - (today - idt).days) if h else None
        left[k] = 999 if d is None else d
        lead = c['발주 소요일']
        stock.append([k, p['기기'], p['규격'], q, 0, w, m, h, d, (idt + dt.timedelta(days=int(q / h))).isoformat() if h else None, up(max(0, h * (c['목표 재고'] - (d or 0)))),
                      '판매 없음' if not h else '품절' if d <= 1 else '긴급 발주' if d < lead else '발주 검토' if d < lead + c['안전재고'] else '과잉' if d > 90 else '정상'])

    A, edge = [], ad - dt.timedelta(days=c['전환 잠정기간'])
    for r in s['광고']:
        if str(r[1]) in opt:
            d = dt.date(r[0] // 10000, r[0] // 100 % 100, r[0] % 100)
            q, amt = (r[7], r[8]) if d > edge else (r[9], r[10])
            A.append((d, r[1], r[2], r[4], r[5], r[6], q, amt, q * unit.get(opt.get(str(r[3])), 0)))

    def judge(oid, label, area, rs, room):
        n, k, f, j, a, m = (sum(r[i] for r in rs) for i in range(3, 9))
        cost = f * vat
        p = m / cost if f else None
        if not f: v, why = '집행 없음', '기간 안에 광고비가 없습니다'
        elif not j and f >= c['판단 최소 광고비']: v, why = '중단 검토', f'광고비 {won(f)}원에 주문 0건. 광고 끄기 검토'
        elif k < c['판단 최소 클릭수'] or not j: v, why = '데이터 부족', f'클릭 {k:.0f}회·주문 {j:.0f}건으로 판단하기 이릅니다'
        elif p < c['축소 기준배수'] and f >= c['판단 최소 광고비']: v, why = '축소', f'주문당 {won((cost - m) / j)}원 손해. 예산 축소 또는 목표 ROAS 상향'
        elif p < c['축소 기준배수']: v, why = '관찰', '손해지만 광고비가 적어 더 지켜봅니다'
        elif room < c['발주 소요일']: v, why = '재고 먼저', '재고가 발주 소요일보다 짧습니다. 발주 후 광고 조정'
        elif p >= c['확대 안전배수'] and j >= c['확대 최소 주문수']: v, why = '확대 후보', f'주문당 {won((m - cost) / j)}원 남음. 소폭 증액 후 7일 관찰'
        else: v, why = '유지', f'주문 {j:.0f}건이라 증액하기 이릅니다' if j < c['확대 최소 주문수'] else '손익분기 근처라 남는 이익이 거의 없습니다' if p < 1.1 else '이익은 나지만 확대 기준에 못 미칩니다'
        budget = '자료 갱신 후' if (sd - ad).days > c['광고 자료 유효기간'] else {'확대 후보': c['예산 조정 폭'], '축소': -c['예산 조정 폭'], '중단 검토': -1}.get(v, 0)
        return [oid, label, area, n, k, f, k / n if n else None, f / k if k else None, j / k if k else None, j, a, a / f if f else None, m,
                cost / j if j else None, m / j if j else None, p, m - cost, v, why, up(asp * j / m * vat * c['확대 안전배수'], 1) if j and m > 0 else None, budget]
    W = [r for r in A if r[0] > ad - dt.timedelta(days=win)]
    area = [judge('필름 전체', '필름 전체', n, [r for r in W if n == '전체' or r[2].startswith(n)], 999) for n in ('전체', '검색 영역', '비검색 영역', '오디언스 플러스')]
    size = {p['코드']: p['규격'] for p in sp}
    opts = [judge(o, size[opt[str(o)]], '전체', [r for r in W if r[1] == o], left[opt[str(o)]]) for o in sorted({r[1] for r in A})]
    opts.sort(key=lambda r: -r[5])
    week = []
    for i in range(8, -1, -1):
        a = ad - dt.timedelta(days=i * 7 + 6)
        rs = [r for r in A if a <= r[0] <= a + dt.timedelta(days=6)]
        f = sum(r[5] for r in rs)
        week.append([a.isoformat(), f, sum(r[6] for r in rs), sum(r[8] for r in rs) / (f * vat) if f else 0])
    price = []
    for t, a, b in s['가격비교']:
        q, m = total(ago(D(a), 1), b)
        n = (D(b) - D(a)).days + 1
        price.append([t, q / n, m / q, m / n])
    first = D(min(r[0] for r in s['판매']))
    days = [(first + dt.timedelta(days=i)).isoformat() for i in range((sd - first).days + 1)]
    pos = {d: i for i, d in enumerate(days)}
    daily = {}
    for d, o, q, m in s['판매']:
        if d in pos:
            v = daily.setdefault(opt[str(o)], [[0, 0] for _ in days])[pos[d]]
            v[0] += q
            v[1] += m
    nv = []
    for k, q in s['네이버계획'].items():
        r = next(r for r in spec if r[0] == k)
        nv.append([k, r[2], q, None, None, None, r[8], q * r[8], r[15], r[17], q * r[17], '입고 전'])
    nv.append(['합계', None, sum(r[2] for r in nv), 0, 0, None, None, sum(r[7] for r in nv), None, None, sum(r[10] for r in nv), None])
    diff = lambda i: f'직전 {win}일 대비 {cur[i] / prev[i] - 1:+.1%}' if prev[i] else ''
    sold = sum(r[11] == '품절' for r in stock)
    t = area[0]
    kpi = [['30일 판매수', '30일 주문금액', '30일 광고비', '광고 후 이익', '반품·취소율', '발주 필요 규격'],
           [cur[0], cur[1], t[5], t[16], rate, sum(r[11] in ('품절', '긴급 발주', '발주 검토') for r in stock)],
           [diff(0), diff(1), f'ROAS {t[11]:.0%}' if t[11] else '', f'여유 배수 {t[15]:.2f}배' if t[15] else '', f"{min(r[0] for r in s['반품'])}~{max(r[0] for r in s['반품'])[5:]}월 자료", f'{len(sp)}개 규격 중 품절 {sold}개']]
    return dict(set=st, kpi=kpi, days=days, daily=daily, spec=spec, stock=stock, area=area, opt=opts, week=week, price=price, nv=nv, kw=s['키워드'], ret=ret, txt=s['문구'], live=None)
