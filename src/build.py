"""잠긴 자료를 풀어 갱신하고, 다시 잠가 site/와 state.enc로 내보냅니다. 실행 기록은 공개되므로 숫자나 오류 원문을 출력하지 않습니다."""
import base64, datetime as dt, hashlib, html, json, os, shutil, sys, tempfile
from pathlib import Path

from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives.ciphers.aead import AESGCM

import business
import rocket
import vertic

ROOT = Path(__file__).resolve().parent.parent
ROUNDS = 600000


def lock(key, data):
    iv = os.urandom(12)
    return iv + AESGCM(key).encrypt(iv, data, None)


def unlock(key, blob):
    return AESGCM(key).decrypt(blob[:12], blob[12:], None)


def main():
    env = {n: os.environ.get(n, '').strip() for n in ('PAGE_PASSWORD', 'DATA_KEY')}
    missing = [n for n in env if not env[n]]
    if missing:
        sys.exit('Secrets에 값이 없습니다: ' + ', '.join(missing))
    if len(env['PAGE_PASSWORD']) < 12:
        sys.exit('PAGE_PASSWORD는 12자 이상이어야 합니다.')
    try:
        dk = base64.b64decode(env['DATA_KEY'], validate=True)
        state = ROOT / 'state.enc'
        s = json.loads(unlock(dk, (state if state.exists() else ROOT / 'seed.enc').read_bytes()))
    except (ValueError, InvalidTag):
        sys.exit('DATA_KEY가 맞지 않아 자료를 열지 못했습니다.')
    if '사업' not in s:      # 전체 상품 자료가 없는 예전 상태라면 한 번만 옮겨 옵니다
        h = json.loads(unlock(dk, (ROOT / 'history.enc').read_bytes()))
        if s.get('원장'):       # 주문 한 건씩 쌓던 자료를 시간별로 묶습니다
            seen = {}
            h['원장'] = vertic.hourly((r[0], seen.setdefault((r[0],), n) != n, r[1], r[2], r[2] * r[3]) for n, r in enumerate(s['원장']))
        h.update({k: {**h[k], **s[k]} for k in ('상품명', '재고기록') if k in s})
        h.update({k: s[k] for k in ('대조', '대조시작') if k in s})
        s = {**s, **h}
    skipped, box, inbox = [], None, ROOT / 'inbox.enc'
    if inbox.exists():
        try:
            box = json.loads(unlock(dk, inbox.read_bytes()))
            box['at'] = dt.datetime.fromisoformat(box['at'])
        except (ValueError, KeyError, InvalidTag):
            skipped.append('컴퓨터가 보낸 자료')
    with tempfile.TemporaryDirectory() as tmp:
        for p in sorted((ROOT / 'ads').glob('*.enc')):
            try:
                raw = unlock(dk, p.read_bytes())
                kind = raw[:4].decode().strip()
                if kind not in ('xlsx', 'csv'):
                    raise ValueError
                (Path(tmp) / f'{p.stem}.{kind}').write_bytes(raw[4:])
            except (ValueError, InvalidTag):
                skipped.append(p.name)
        s = vertic.refresh(s, tmp, box)
    if (ROOT / 'names.enc').exists():       # 수집을 시작하기 전에 팔다 만 상품의 이름
        try:
            for o, n in json.loads(unlock(dk, (ROOT / 'names.enc').read_bytes())).items():
                s['상품명'][o] = s['상품명'].get(o) or n
        except (ValueError, InvalidTag):
            skipped.append('names.enc')
    if (ROOT / 'rocket.enc').exists():      # 직접 내려받은 판매분석, 정산현황, 반품의 월별 합계
        try:
            rocket.join(s, json.loads(unlock(dk, (ROOT / 'rocket.enc').read_bytes())))
        except (ValueError, KeyError, InvalidTag):
            skipped.append('rocket.enc')
    age = (vertic.now() - dt.datetime.fromisoformat(s['수집'])).total_seconds() / 3600 if s.get('수집') else None
    if age is None:
        s['오류']['쿠팡 자료 수집 확인'] = '아직 컴퓨터에서 받은 쿠팡 자료가 없습니다. 수집 프로그램을 켜 주세요.'
    elif age > 3:
        s['오류']['쿠팡 자료 수집 확인'] = f"{f'{age / 24:.0f}일' if age >= 48 else f'{age:.0f}시간'}째 새 자료가 없습니다. 컴퓨터의 수집 프로그램이 켜져 있는지 확인해 주세요."
    if skipped:
        s['오류']['잠근 파일 확인'] = f"열지 못한 파일이 있습니다: {', '.join(skipped)}. 같은 DATA_KEY로 잠갔는지 확인해 주세요."
    s.setdefault('소금', base64.b64encode(os.urandom(16)).decode())

    today = vertic.now().date()
    d = vertic.compute(s, today)
    al = [[k, v] for k, v in s['오류'].items()]
    if s.get('새옵션'):
        al.append(['연결 안 된 필름 옵션', '판매 합계에서 빠져 있습니다: ' + ', '.join(f'{k} {v}' for k, v in s['새옵션'].items())])
    recent = (vertic.now() - dt.timedelta(days=3)).isoformat()
    for when, kind, name, what, why in s.get('파일', {}).get('결과', []):
        if what in ('검토 필요', '넣지 않음') and when >= recent:
            al.append([f'{name} {what}', why])
    c = s.get('대조')
    if c and c['API'] != c['기존']:
        al.append(['기존 시트와 판매 대조', f"{s['대조시작']}~{s['기존자료끝']} 판매가 API {c['API'][0]:,}개 {c['API'][1]:,}원, 기존 시트 {c['기존'][0]:,}개 {c['기존'][1]:,}원으로 다릅니다."])
    t = s.get('오늘') or ['', 0, 0]
    d['live'] = {'갱신': s['갱신'], '오늘': t[1:] if t[0] == today.isoformat() else None, '알림': [[html.escape(a), html.escape(b)] for a, b in al],
                 '잠금키': env['DATA_KEY'], '올리기': f"https://github.com/{os.environ.get('GITHUB_REPOSITORY', '')}/upload/main/ads"}
    whole = {**business.payload(s), '알림': d['live']['알림'], '갱신': s['갱신'], 'nv': d['nv'], 'nvnote': d['txt']['네이버설명']}
    desk, sheet = business.ops(s), business.ops(s, True)
    pk = hashlib.pbkdf2_hmac('sha256', env['PAGE_PASSWORD'].encode(), base64.b64decode(s['소금']), ROUNDS)
    gate = (ROOT / 'src/lock.html').read_text(encoding='utf-8').replace('SALT', s['소금']).replace('ROUNDS', str(ROUNDS))
    for folder, source, data in (('site', 'one.html', sheet), ('site/all', 'home.html', whole), ('site/ops', 'ops.html', desk), ('site/film', 'page.html', d)):
        out = ROOT / folder
        out.mkdir(exist_ok=True)
        page = (ROOT / 'src' / source).read_text(encoding='utf-8').replace('/*METRICS*/', (ROOT / 'src/metrics.js').read_text(encoding='utf-8')).replace('/*MODEL*/', (ROOT / 'src/model.js').read_text(encoding='utf-8')).replace('/*TABLE*/', (ROOT / 'src/table.js').read_text(encoding='utf-8')).replace('/*GRID*/', (ROOT / 'src/grid.js').read_text(encoding='utf-8')).replace('/*DATA*/null', json.dumps(data, ensure_ascii=False, separators=(',', ':')).replace('<', '\\u003c'))
        (out / 'index.html').write_text(gate, encoding='utf-8')
        (out / 'data.enc').write_bytes(lock(pk, page.encode()))
    shutil.copy(ROOT / 'src/font.woff2', ROOT / 'site/font.woff2')
    (ROOT / 'state.enc').write_bytes(lock(dk, json.dumps(s, ensure_ascii=False).encode()))
    print('갱신 완료.', '문제 없음' if not al else f'확인할 일 {len(al)}건이 있습니다. 내용은 대시보드에서 확인하세요.')


if __name__ == '__main__':
    main()
