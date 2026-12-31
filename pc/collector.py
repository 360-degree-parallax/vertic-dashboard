"""쿠팡 판매·재고를 30분마다 조회해 암호화한 뒤 깃허브로 보냅니다. 쿠팡에는 조회 요청만 보냅니다."""
import base64, getpass, hashlib, json, os, re, sys, time
import urllib.error, urllib.request
from pathlib import Path

from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives.ciphers.aead import AESGCM

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / 'src'))
import coupang
import fetch
import files
import incoming
import vertic

REPO = '360-degree-parallax/vertic-dashboard'
GITHUB = os.environ.get('VERTIC_GITHUB', 'https://api.github.com')
KEYS = Path(os.environ.get('VERTIC_KEYS') or Path.home() / '.vertic' / 'collector.json')
EVERY = 1800
FOLDER = Path(os.environ.get('VERTIC_FOLDER') or Path.home() / '버틱 자료')
ORDERS = KEYS.with_name('orders.json')
WEB = fetch.Web(FOLDER)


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


class Orders:
    """주문번호를 가려서 이 컴퓨터에만 쌓습니다. 반품을 원주문에 잇고 정산 주문을 확인할 때만 씁니다."""
    def __init__(self, keys):
        self.keys, self.key = keys, keys['data']
        try:
            self.x = json.loads(ORDERS.read_text())
        except (OSError, ValueError):
            self.x = {'부터': None, '주문': {}}

    def keep(self, o):
        d = vertic.dt.datetime.fromtimestamp(int(o['paidAt']) / 1000, vertic.KST).date().isoformat()
        self.x['주문'][files.hide(self.key, o['orderId'], '')] = [d, 0]
        for i in o.get('orderItems') or []:
            self.x['주문'][files.hide(self.key, o['orderId'], str(i['vendorItemId']))] = [d, int(i['salesQuantity'])]

    def cover(self, start):
        """start부터의 주문을 갖추고 있지 않으면 한 번만 더 받습니다."""
        have = vertic.D(self.x['부터']) if self.x['부터'] else vertic.now().date() + vertic.dt.timedelta(days=1)
        if start < have:
            print('주문 연결 자료를 받는 중입니다. 처음 한 번은 몇 분 걸립니다.', flush=True)
            vertic.fetch_orders(self.keys, start, have - vertic.dt.timedelta(days=1), self.keep)
            self.x['부터'] = start.isoformat()

    def save(self):
        ORDERS.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
        with os.fdopen(os.open(ORDERS, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600), 'w') as f:
            json.dump(self.x, f)


def desk(keys, s, book, box):
    """자료 폴더를 읽습니다. 여기서 문제가 생겨도 판매·재고는 그대로 보냅니다."""
    today = vertic.now().date()
    files.prepare(FOLDER)
    f = s.get('파일', {})
    known = [[r['표시'], r['버전']] for r in f.get('보고서', [])] + f.get('지난표시', [])
    if any(p.suffix in ('.xlsx', '.csv') and [hashlib.sha256(p.read_bytes()).hexdigest(), files.VERSION] not in known for p in (FOLDER / '반품').glob('[!~.]*')):
        try:
            book.cover(today - vertic.dt.timedelta(days=100))
        except vertic.Stop as e:
            print(f'원주문을 받지 못해 반품을 주문에 잇지 못했습니다: {e}', flush=True)
    box['파일'] = files.scan(FOLDER, known, keys['data'], book.x['주문'])
    for r in box['파일']['보고서']:
        print(f"  [{r['종류']}] {r['유형']} {'~'.join(r['기간'])} 읽음" + (f", 검색어 {r['키워드']['상태']}" if r['종류'] == '광고' else ''), flush=True)
    for kind, name, what, why in box['파일']['결과']:
        print(f'  [{kind}] {name} {what}: {why}', flush=True)
    done = s.get('정산확인', {})
    for [month] in box['파일']['표'].get('정산/확인할달.csv', [])[:3]:
        if not re.fullmatch(r'20\d\d-(0[1-9]|1[0-2])', month) or month >= today.strftime('%Y-%m') or done.get(month, {}).get('확인', '')[:10] == today.isoformat() or all(done.get(month, {}).get(k, {}).get('응답') == '정상' for k in ('매출내역', '지급내역')):
            continue
        try:
            book.cover(vertic.D(month + '-01') - vertic.dt.timedelta(days=45))
        except vertic.Stop:
            continue
        got = vertic.settlement_check(keys, month, lambda o: files.hide(book.key, o, '') in book.x['주문'])
        box.setdefault('정산확인', {})[month] = got
        print(f"  정산 API {month}: " + ', '.join(f"{k} {v['응답']} 원본 {v['원본']}건 일치 {v['로켓그로스 일치']}" for k, v in got.items() if isinstance(v, dict)), flush=True)


def collect(keys, s):
    now = vertic.now()
    start = vertic.sales_range(s, now.date())
    book = Orders(keys)
    box = {'at': now.isoformat(timespec='seconds'), '시작': start.isoformat(), '시작시각': int(vertic.dt.datetime.combine(start, vertic.dt.time(), vertic.KST).timestamp() * 1000), '판매': None, '재고': None, '오류': {}}
    for name, f in (('판매', lambda: vertic.fetch_orders(keys, start, now.date(), book.keep)), ('재고', lambda: vertic.fetch_stock(keys))):
        try:
            box[name] = f()
        except vertic.Stop as e:
            box['오류'][name] = str(e)
        except (KeyError, TypeError, ValueError) as e:
            box['오류'][name] = f'쿠팡이 예상과 다른 형식으로 답했습니다({type(e).__name__}: {e}).'
    if not s.get('지난끝') and s.get('원장') and box['판매'] is not None:
        print('수집을 시작하기 전의 주문을 한 번만 받는 중입니다. 몇 분 걸릴 수 있습니다.', flush=True)
        try:
            box['지난'] = vertic.fetch_past(keys, vertic.dt.datetime.fromtimestamp(min(r[0] for r in s['원장']) / 1000, vertic.KST).date())
        except (vertic.Stop, KeyError, TypeError, ValueError):
            print('지난 주문은 다음 수집 때 다시 받습니다.', flush=True)
    if now.date().isoformat() not in (s.get('더', {}).get('판매가', {}).get('때', '')[:10], s.get('더', {}).get('시도', {}).get('판매가', '')[:10]):
        print('판매가, 쿠폰, 지급내역, 문의를 받는 중입니다. 하루 한 번은 몇 분 걸립니다.', flush=True)
    if not box['오류']:         # 주문·재고가 막혔으면 다른 조회도 하지 않습니다
        box['더'] = coupang.collect(keys, s, box['재고'])
        for k, v in box['더']['오류'].items():
            print(f'  {k}: {v} 판매와 재고는 그대로 보냅니다.', flush=True)
    try:
        path = FOLDER / 'incoming.json'
        if path.is_file():
            try:
                box['incoming'] = incoming.read(path)
            except (ValueError, KeyError, TypeError, OSError):
                print('입고 자료 검증 실패. 직전 검증본을 유지합니다.', flush=True)
        fail = fetch.run(WEB)
        mine, bad = incoming.folder(FOLDER, now.date())
        bad = fail + bad
        if mine and mine['day'] >= box.get('incoming', {}).get('day', ''):      # 맥 자료와 파일이 다 있으면 나중 것을 씁니다
            box['incoming'] = mine
            print('  [입고] ' + ', '.join(f"{ {'wing': '쿠팡 미입고', 'cn': 'CN 출고 대기'}[k] } {sum(r[2] for r in mine[k]):,}개({d} 파일)" for k, d in mine['at'].items()), flush=True)
        for name, why in bad:
            print(f'  [입고] {name}: {why}', flush=True)
        desk(keys, s, book, box)
        box['파일']['결과'] += [['입고', name, '확인 필요', why] for name, why in bad]
        book.save()
    except (OSError, ValueError, KeyError, TypeError) as e:
        print(f'자료 폴더를 읽지 못했습니다. 판매와 재고는 그대로 보냅니다. ({type(e).__name__})', flush=True)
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
    if '--check' in sys.argv:           # 파일의 열과 검색어 상태만 이 화면에 보여 주고 끝냅니다
        files.prepare(FOLDER)
        print(f'자료 폴더: {FOLDER}')
        print('\n'.join(files.inspect(FOLDER)) or '아직 넣은 보고서가 없습니다.')
        return
    keys = ask() if '--reset' in sys.argv or not KEYS.exists() else json.loads(KEYS.read_text())
    if '--incoming' in sys.argv:        # 입고 엑셀을 받는 순서를 한 번 보여 주고, 끝나면 이어서 수집합니다
        fetch.setup(WEB)
    elif not fetch.load():
        print('입고 파일 자동 받기는 아직 설정 전입니다. 이 창을 닫고 setup_incoming 파일을 한 번 실행해 주세요.', flush=True)
    print('쿠팡 자료를 받는 중입니다. 이 창을 닫으면 수집이 멈춥니다.', flush=True)
    print(f'보고서와 발주·자금표를 넣는 폴더: {FOLDER}', flush=True)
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
    finally:
        WEB.close()
