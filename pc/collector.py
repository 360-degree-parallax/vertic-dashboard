"""쿠팡 판매·재고를 30분마다 조회해 암호화한 뒤 깃허브로 보냅니다. 쿠팡에는 조회 요청만 보냅니다."""
import base64, getpass, json, os, re, sys, time
import urllib.error, urllib.request
from pathlib import Path

from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives.ciphers.aead import AESGCM

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / 'src'))
import vertic

REPO = '360-degree-parallax/vertic-dashboard'
GITHUB = os.environ.get('VERTIC_GITHUB', 'https://api.github.com')
KEYS = Path(os.environ.get('VERTIC_KEYS') or Path.home() / '.vertic' / 'collector.json')
EVERY = 1800


class Setup(Exception):
    """저장한 값 하나가 틀려서 다시 받아야 하는 경우: Setup(값 이름, 안내)"""


def github(keys, method, path, body=None, raw=False):
    req = urllib.request.Request(f'{GITHUB}/repos/{REPO}/{path}', method=method, data=json.dumps(body).encode() if body is not None else None, headers={
        'Authorization': f"Bearer {keys['token']}", 'Accept': 'application/vnd.github.raw+json' if raw else 'application/vnd.github+json', 'User-Agent': 'vertic-collector', 'Content-Type': 'application/json'})
    with urllib.request.urlopen(req, timeout=60) as r:
        data = r.read()
    return data if raw else json.loads(data) if data else None


def load_state(keys):
    for path in ('contents/state.enc?ref=data', 'contents/seed.enc?ref=main'):
        try:
            blob = github(keys, 'GET', path, raw=True)
            break
        except urllib.error.HTTPError as e:
            if e.code in (401, 403):
                raise Setup('token', '깃허브 토큰이 맞지 않거나 만료됐습니다.')
            if e.code != 404 or path.endswith('main'):
                raise
    try:
        return json.loads(AESGCM(base64.b64decode(keys['data'])).decrypt(blob[:12], blob[12:], None))
    except (ValueError, InvalidTag):
        raise Setup('data', 'DATA_KEY가 맞지 않습니다.')


def collect(keys, s):
    now = vertic.now()
    start = vertic.sales_range(s, now.date())
    box = {'at': now.isoformat(timespec='seconds'), '시작': start.isoformat(), '시작시각': int(vertic.dt.datetime.combine(start, vertic.dt.time(), vertic.KST).timestamp() * 1000), '판매': None, '재고': None, '오류': {}}
    for name, f in (('판매', lambda: vertic.fetch_orders(keys, start, now.date())), ('재고', lambda: vertic.fetch_stock(keys))):
        try:
            box[name] = f()
        except vertic.Stop as e:
            box['오류'][name] = str(e)
        except (KeyError, TypeError, ValueError) as e:
            box['오류'][name] = f'쿠팡이 예상과 다른 형식으로 답했습니다({type(e).__name__}: {e}).'
    return box


def send(keys, box, branch='inbox'):
    """이전 자료가 쌓이지 않도록 매번 커밋 하나로 덮어씁니다."""
    iv = os.urandom(12)
    blob = iv + AESGCM(base64.b64decode(keys['data'])).encrypt(iv, json.dumps(box, ensure_ascii=False).encode(), None)
    try:
        b = github(keys, 'POST', 'git/blobs', {'content': base64.b64encode(blob).decode(), 'encoding': 'base64'})['sha']
        t = github(keys, 'POST', 'git/trees', {'tree': [{'path': 'inbox.enc', 'mode': '100644', 'type': 'blob', 'sha': b}]})['sha']
        c = github(keys, 'POST', 'git/commits', {'message': '잠근 수집 자료', 'tree': t, 'parents': []})['sha']
        try:
            github(keys, 'PATCH', f'git/refs/heads/{branch}', {'sha': c, 'force': True})
        except urllib.error.HTTPError as e:
            if e.code not in (404, 422):
                raise
            github(keys, 'POST', 'git/refs', {'ref': f'refs/heads/{branch}', 'sha': c})
        if branch == 'inbox':
            github(keys, 'POST', 'dispatches', {'event_type': 'collected'})
    except urllib.error.HTTPError as e:
        if e.code in (401, 403, 404):
            raise Setup('token', '깃허브에 보낼 권한이 없습니다. 토큰의 저장소가 vertic-dashboard이고 Contents가 Read and write인지 확인해 주세요.')
        raise


def ask(old=None):
    print(('\n아래 값만 다시 입력해 주세요.' if old else '\n처음 한 번만 값을 입력합니다.') + ' 이 컴퓨터에만 저장되고, 비밀 값은 화면에 보이지 않습니다.')
    print('붙여 넣기가 안 되면 창 안에서 마우스 오른쪽 버튼을 눌러 보세요.\n')
    out = dict(old or {})
    for k, label, hidden in (('vendor', '쿠팡 업체코드', 0), ('access', '쿠팡 Access Key', 0), ('secret', '쿠팡 Secret Key', 1), ('data', 'DATA_KEY', 1), ('token', '깃허브 토큰', 1)):
        while not out.get(k):
            v = (getpass.getpass if hidden else input)(f'{label}: ').strip()
            if not v or re.search(r'[^\x21-\x7e]', v):
                print('  값이 비었거나 잘못 붙여졌습니다. 다시 입력해 주세요.')
                continue
            out[k] = v
            if hidden:
                print(f'  {len(v)}글자를 입력했습니다.')
    KEYS.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    with os.fdopen(os.open(KEYS, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600), 'w') as f:
        json.dump(out, f)
    return out


def once(keys):
    box = collect(keys, load_state(keys))
    send(keys, box)
    stamp = box['at'][5:16].replace('T', ' ')
    if not box['오류']:
        print(f"{stamp}  보냈습니다. 판매 주문 {len(box['판매']):,}건, 재고 옵션 {len(box['재고']):,}개", flush=True)
        return True
    ip = re.search(r'ip address ([\d.]+) is not allowed', ' '.join(box['오류'].values()))
    if ip:
        print(f'{stamp}  쿠팡이 이 컴퓨터를 막았습니다. WING의 Open API 키 화면에 IP {ip[1]} 을 추가해 주세요. 기존 IP는 지우지 마세요.', flush=True)
    else:
        for k, v in box['오류'].items():
            print(f'{stamp}  {k}: {v}', flush=True)
    return False


def main():
    keys = ask() if '--reset' in sys.argv or not KEYS.exists() else json.loads(KEYS.read_text())
    print('쿠팡 자료를 받는 중입니다. 이 창을 닫으면 수집이 멈춥니다.', flush=True)
    while True:
        wait = 300
        try:
            wait = EVERY if once(keys) else 300
        except Setup as e:
            name, text = e.args
            print(text)
            keys = ask({k: v for k, v in keys.items() if k != name})
            continue
        except (OSError, ValueError) as e:
            print(f'보내지 못했습니다. 5분 뒤 다시 시도합니다. ({e})', flush=True)
        if '--once' in sys.argv:
            return
        time.sleep(wait)


if __name__ == '__main__':
    try:
        main()
    except KeyboardInterrupt:
        pass
