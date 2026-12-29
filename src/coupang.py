"""주문·재고 말고 더 받는 쿠팡 조회 자료: 판매가와 판매 상태, 즉시할인쿠폰, 지급내역, 고객문의. 조회(GET)만 합니다.
하나가 실패해도 주문·재고와 나머지 자료에는 영향이 없습니다. 문의 본문, 주문번호, 계좌정보는 컴퓨터 밖으로 보내지 않습니다."""
import datetime as dt
import re
import time

import vertic
from vertic import D, KST, Stop, call, money, now

GAP = min(vertic.GAP, .3)
SELLER = '/v2/providers/seller_api/apis/api/v1/marketplace'
KINDS = (('불량·교환·반품', '불량|파손|하자|교환|반품|환불|찢|깨'), ('규격·호환', '인치|사이즈|규격|크기|호환|모델|맞는|맞을|맞나|가로|세로|비율|몇 ?cm'),
         ('배송·입고', '배송|도착|언제|입고|출고|품절'), ('부착·사용법', '부착|붙|떼|접착|설치|사용|방법|기포'))


def rows(body):
    d = body.get('data')
    d = d.get('content') if isinstance(d, dict) else d
    if d is None:
        return []
    if not isinstance(d, list) or not all(isinstance(x, dict) for x in d):
        raise Stop('쿠팡이 예상과 다른 형식으로 답했습니다.')
    return d


def turn(keys, path, params, key, page, start):
    """쪽 번호로 넘기는 목록을 끝까지 받습니다. 새 줄이 없으면 멈춥니다."""
    out, n = {}, start
    while True:
        got = {str(r[key]): r for r in rows(call(keys, path, {**params, page: n}, shape='any'))}
        new = got.keys() - out.keys()
        out.update(got)
        if not new:
            return list(out.values())
        n += 1
        if n - start > 300:
            raise Stop('쿠팡 목록을 끝까지 받지 못했습니다.')
        time.sleep(GAP)


def offers(product):
    """상품 한 개에서 로켓그로스 옵션의 [정가, 판매가]를 꺼냅니다. 판매자배송 옵션은 넣지 않습니다."""
    out = {}
    for i in product.get('items') or []:
        r = i.get('rocketGrowthItemData')
        if not isinstance(r, dict):
            if any(isinstance(i.get(k), dict) for k in ('marketplaceItemData', 'marketPlaceItemData')):
                continue
            r = i
        p = r.get('priceData') if isinstance(r.get('priceData'), dict) else r
        if r.get('vendorItemId') and p.get('salePrice') is not None:
            out[str(r['vendorItemId'])] = [money(p.get('originalPrice') or 0), money(p['salePrice'])]
    return out


def prices(keys, stock):
    """{옵션: [정가, 판매가, 판매 중인지]}. 판매 상태는 재고가 있는 옵션만 묻고, 답이 없으면 None입니다."""
    ids, token, seen = [], '', set()
    while True:
        body = call(keys, SELLER + '/seller-products', {'vendorId': keys['vendor'], 'businessTypes': 'rocketGrowth', 'maxPerPage': 100, **({'nextToken': token} if token else {})})
        ids += [r['sellerProductId'] for r in body['data'] if '삭제' not in str(r.get('statusName'))]
        token = str(body.get('nextToken') or '')
        if not token:
            break
        if token in seen:
            raise Stop('쿠팡 상품 목록을 끝까지 받지 못했습니다.')
        seen.add(token)
        time.sleep(GAP)
    out = {}
    for i in dict.fromkeys(ids):
        body = call(keys, f'{SELLER}/seller-products/{i}', {}, shape='any')
        if not isinstance(body.get('data'), dict):
            raise Stop('쿠팡 상품이 예상과 다른 형식입니다.')
        out.update({o: [*v, None] for o, v in offers(body['data']).items()})
        time.sleep(GAP)
    bad = 0
    for o in [o for o in out if (stock or {}).get(o, [0])[0] > 0]:
        try:
            r = call(keys, f'{SELLER}/vendor-items/{o}/inventories', {}, shape='any').get('data') or {}
            out[o][2] = r['onSale'] if isinstance(r.get('onSale'), bool) else None
            bad = 0
        except Stop:
            bad += 1
            if bad == 3:        # 로켓그로스 옵션에는 답하지 않는 것으로 보고 묻기를 그만둡니다
                break
        time.sleep(GAP)
    return out


def coupons(keys):
    """지금 걸려 있는 즉시할인쿠폰 [[이름, 종류, 할인, 최대 할인, 끝나는 때, [옵션]]]"""
    base, out = f"/v2/providers/fms/apis/api/%s/vendors/{keys['vendor']}/coupons", []
    for c in turn(keys, base % 'v2', {'status': 'APPLIED', 'size': 50, 'sort': 'desc'}, 'couponId', 'page', 1):
        items = turn(keys, f"{base % 'v1'}/{c['couponId']}/items", {'status': 'APPLIED', 'size': 100, 'sort': 'desc'}, 'vendorItemId', 'page', 0)
        out.append([str(c.get('promotionName') or '')[:60], str(c.get('type') or ''), money(c.get('discount') or 0), money(c.get('maxDiscountPrice') or 0), str(c.get('endAt') or '')[:16], sorted(str(i['vendorItemId']) for i in items)])
        time.sleep(GAP)
    return out


def payouts(keys, first, have):
    """{매출인식월: [[유형, 지급일, 시작, 끝, 총판매액, 판매수수료, 즉시할인쿠폰, 다운로드쿠폰, 최종지급액, 지급 완료인지]]}
    모두 지급이 끝난 지난 달은 다시 묻지 않습니다."""
    out, m, end = {}, first.replace(day=1), now().date().replace(day=1)
    n = lambda r, k: money(r.get(k) or 0)
    while m <= end:
        k = f'{m:%Y-%m}'
        old = have.get(k)
        if not (old and all(r[9] for r in old) and (end - m).days > 95):
            got = call(keys, '/v2/providers/marketplace_openapi/apis/api/v1/settlement-histories', {'revenueRecognitionYearMonth': k}, any_list=True)['data']
            out[k] = [[str(r.get('settlementType') or ''), str(r.get('settlementDate') or '')[:10], str(r.get('revenueRecognitionDateFrom') or '')[:10], str(r.get('revenueRecognitionDateTo') or '')[:10],
                       n(r, 'totalSale'), n(r, 'serviceFee'), n(r, 'sellerDiscountCoupon'), n(r, 'downloadableCoupon'), n(r, 'finalAmount'), r.get('status') == 'DONE'] for r in got]
            time.sleep(GAP)
        m = (m + dt.timedelta(days=32)).replace(day=1)
    return out


def kind(text):
    return next((k for k, w in KINDS if re.search(w, text)), '그 밖')


def asks(keys, days=28):
    """[[날짜, 옵션, 답했는지, 유형, 창구]]. 본문은 이 컴퓨터에서 유형만 가려내고 버립니다."""
    out, b = [], now().date()
    base = f"/v2/providers/openapi/apis/api/v5/vendors/{keys['vendor']}/"
    for _ in range(days // 7):
        a = b - dt.timedelta(days=6)
        when = {'vendorId': keys['vendor'], 'inquiryStartAt': a.isoformat(), 'inquiryEndAt': b.isoformat()}
        for r in turn(keys, base + 'onlineInquiries', {**when, 'answeredType': 'ALL', 'pageSize': 50}, 'inquiryId', 'pageNum', 1):
            out.append([str(r.get('inquiryAt') or a)[:10], str(r.get('vendorItemId') or ''), bool(r.get('commentDtoList')), kind(str(r.get('content') or '')), '상품문의'])
        for r in turn(keys, base + 'callCenterInquiries', {**when, 'partnerCounselingStatus': 'NO_ANSWER', 'pageSize': 30}, 'inquiryId', 'pageNum', 1):
            o = r.get('vendorItemId')
            o = o[0] if isinstance(o, list) and o else o
            out.append([str(r.get('inquiryAt') or a)[:10], '' if isinstance(o, list) else str(o or ''), False, kind(str(r.get('content') or '')), '고객센터'])
        b = a - dt.timedelta(days=1)
    return out


def collect(keys, s, stock):
    """문의는 매번, 나머지는 하루에 한 번 받습니다. {이름: {'때', '줄'}, '오류': {이름: 안내}}"""
    old, t, out = s.get('더', {}), now().isoformat(timespec='minutes'), {'오류': {}}
    first = min((r[0] for r in s.get('원장') or []), default=None)
    first = dt.datetime.fromtimestamp(first / 1000, KST).date() if first else now().date()
    todo = (('문의', lambda: asks(keys)), ('쿠폰', lambda: coupons(keys)), ('지급', lambda: payouts(keys, first, old.get('지급', {}).get('줄', {}))), ('판매가', lambda: prices(keys, stock)))
    for name, f in todo:
        if name != '문의' and old.get(name, {}).get('때', '')[:10] == t[:10] or old.get('시도', {}).get(name, '')[:10] == t[:10]:
            continue
        try:
            out[name] = {'때': t, '줄': f()}
        except Stop as e:
            code = re.search(r'HTTP \d+', str(e))
            out['오류'][name] = f'쿠팡이 답하지 않았습니다({code[0]}).' if code else str(e)[:120]
        except (KeyError, TypeError, ValueError, AttributeError) as e:
            out['오류'][name] = f'예상과 다른 형식입니다({type(e).__name__}).'
    return out


def merge(s, got, at):
    """받은 것만 바꿉니다. 실패한 것은 지난 값을 두고 오늘은 다시 묻지 않습니다."""
    x = s.setdefault('더', {})
    tried, bad = x.setdefault('시도', {}), x.setdefault('오류', {})
    for name in ('문의', '쿠폰', '지급', '판매가'):
        if name in got:
            v = got[name]
            if name == '지급':
                v = {**v, '줄': {**x.get('지급', {}).get('줄', {}), **v['줄']}}
            x[name] = v
            tried.pop(name, None)
            bad.pop(name, None)
        elif name in got['오류']:
            tried[name], bad[name] = at, got['오류'][name]


def after(price, coupon):
    """쿠폰을 뺀 값. 정률은 최대 할인액까지만 뺍니다. 모르는 종류는 None"""
    _, what, cut, most, *_ = coupon
    if what == 'RATE':
        off = price * cut // 100
        return price - (min(off, most) if most else off)
    return max(0, price - cut) if what in ('PRICE', 'FIXED_WITH_QUANTITY') else None
