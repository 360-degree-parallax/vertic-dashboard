"""잠긴 자료를 풀어 갱신하고, 다시 잠가 site/와 state.enc로 내보냅니다. 실행 기록은 공개되므로 숫자나 오류 원문을 출력하지 않습니다."""
import base64, hashlib, html, json, os, sys, tempfile
from pathlib import Path

from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives.ciphers.aead import AESGCM

import vertic

ROOT = Path(__file__).resolve().parent.parent
ROUNDS = 600000


def lock(key, data):
    iv = os.urandom(12)
    return iv + AESGCM(key).encrypt(iv, data, None)


def unlock(key, blob):
    return AESGCM(key).decrypt(blob[:12], blob[12:], None)


def main():
    names = {'vendor': 'COUPANG_VENDOR_ID', 'access': 'COUPANG_ACCESS_KEY', 'secret': 'COUPANG_SECRET_KEY'}
    env = {n: os.environ.get(n, '').strip() for n in (*names.values(), 'PAGE_PASSWORD', 'DATA_KEY')}
    missing = [n for n in ('PAGE_PASSWORD', 'DATA_KEY') if not env[n]]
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
    keys = {k: env[n] for k, n in names.items()}
    skipped = []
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
        keys['ads'] = tmp
        s = vertic.refresh(s, keys)
    if not all(keys[k] for k in names):
        for k in ('쿠팡 판매 수집 확인', '쿠팡 재고 수집 확인'):
            s['오류'][k] = '깃허브 Secrets에 쿠팡 키 3개가 모두 들어 있는지 확인해 주세요.'
    if skipped:
        s['오류']['광고 보고서 잠금 확인'] = f"{', '.join(skipped)}을 열지 못했습니다. 대시보드에서 다시 잠가 올려 주세요."
    s.setdefault('소금', base64.b64encode(os.urandom(16)).decode())

    today = vertic.now().date()
    d = vertic.compute(s, today)
    al = [[k, v] for k, v in s['오류'].items()]
    if s.get('새옵션'):
        al.append(['연결 안 된 필름 옵션', '판매 합계에서 빠져 있습니다: ' + ', '.join(f'{k} {v}' for k, v in s['새옵션'].items())])
    c = s.get('대조')
    if c and c['API'] != c['기존']:
        al.append(['기존 시트와 판매 대조', f"{s['대조시작']}~{s['기존자료끝']} 판매가 API {c['API'][0]:,}개 {c['API'][1]:,}원, 기존 시트 {c['기존'][0]:,}개 {c['기존'][1]:,}원으로 다릅니다."])
    t = s.get('오늘') or ['', 0, 0]
    d['live'] = {'갱신': s['갱신'], '오늘': t[1:] if t[0] == today.isoformat() else [0, 0], '알림': [[html.escape(a), html.escape(b)] for a, b in al],
                 '잠금키': env['DATA_KEY'], '올리기': f"https://github.com/{os.environ.get('GITHUB_REPOSITORY', '')}/upload/main/ads"}
    page = (ROOT / 'src/page.html').read_text(encoding='utf-8').replace('/*DATA*/null', json.dumps(d, ensure_ascii=False).replace('<', '\\u003c'))
    pk = hashlib.pbkdf2_hmac('sha256', env['PAGE_PASSWORD'].encode(), base64.b64decode(s['소금']), ROUNDS)
    site = ROOT / 'site'
    site.mkdir(exist_ok=True)
    (site / 'index.html').write_text((ROOT / 'src/lock.html').read_text(encoding='utf-8').replace('SALT', s['소금']).replace('ROUNDS', str(ROUNDS)), encoding='utf-8')
    (site / 'data.enc').write_bytes(lock(pk, page.encode()))
    (ROOT / 'state.enc').write_bytes(lock(dk, json.dumps(s, ensure_ascii=False).encode()))
    print('갱신 완료.', '문제 없음' if not al else f'확인할 일 {len(al)}건이 있습니다. 내용은 대시보드에서 확인하세요.')


if __name__ == '__main__':
    main()
