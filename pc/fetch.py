"""WING과 CN인사이더의 엑셀을 브라우저로 받아 입고 폴더에 넣습니다.
로그인은 사람이 합니다. 처음 한 번 사람이 누른 다운로드 순서를 이 컴퓨터에만 적어 두고 그대로 다시 누릅니다.
입력한 글자(아이디, 비밀번호 등)는 적지 않고, 주문·결제처럼 자료를 바꾸는 단추는 기억하지도 누르지도 않습니다."""
import json, os, re, sys, time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / 'src'))
import files
import incoming

HOME = Path(os.environ.get('VERTIC_KEYS') or Path.home() / '.vertic' / 'collector.json').parent
RECIPE, PROFILE = HOME / 'pages.json', HOME / 'browser'
SITES = {'wing': ('쿠팡 WING 입고 내역', os.environ.get('VERTIC_WING', 'https://wing.coupang.com')),
         'cn': ('CN인사이더 발주·출고 내역', os.environ.get('VERTIC_CN', 'https://www.cninsider.co.kr'))}
EVERY = 3 * 3600
RISKY = re.compile('결제|구매|주문하기|주문서|발주하기|발주 ?생성|입고 ?생성|취소|삭제|저장|등록|수정|신청|승인|확정|동의|출고 ?요청|입고 ?요청하기|업로드|로그아웃')
SAFE = re.compile('다운|내려받|download|(관리|내역|목록|조회|현황)$', re.I)
JS = r"""(() => { if (window.__vt) return; window.__vt = 1; let last = null, at = 0;
 const path = el => { const p = []; for (let e = el; e && e.nodeType === 1 && e.tagName !== 'HTML'; e = e.parentElement) { const s = e.parentElement ? [...e.parentElement.children].filter(x => x.tagName === e.tagName) : [e]; p.unshift(e.tagName.toLowerCase() + ':nth-of-type(' + (s.indexOf(e) + 1) + ')') } return p.join('>') };
 const say = el => (el.innerText || el.value && el.type !== 'text' && el.type !== 'password' && el.value || el.title || el.getAttribute('aria-label') || '').replace(/\s+/g, ' ').trim().slice(0, 60);
 document.addEventListener('click', e => { if (!e.isTrusted) return; const t = e.composedPath()[0]; if (!t || t.nodeType !== 1) return;
  if (last && last.control === t && Date.now() - at < 300) return; last = t.closest('label'); at = Date.now();
  if (t.matches('input:not([type=button]):not([type=submit]):not([type=checkbox]):not([type=radio]),textarea')) return;
  const el = t.closest('button,a,[role=button],[role=tab],[role=menuitem],[role=option],label,input,li,[onclick]') || t, tag = el.tagName.toLowerCase(), text = say(el);
  const same = [...document.querySelectorAll(tag)].filter(x => say(x) === text);
  window.vtClick({ tag, text, id: /^[A-Za-z][\w-]*$/.test(el.id) && !/\d{3}/.test(el.id) ? el.id : '', nth: same.indexOf(el), path: path(el) }) }, true) })()"""


class Need(Exception):
    """사람이 해야 할 일"""


def load():
    try:
        return json.loads(RECIPE.read_text(encoding='utf-8'))
    except (OSError, ValueError):
        return {}


def store(x):
    HOME.mkdir(mode=0o700, parents=True, exist_ok=True)
    with os.fdopen(os.open(RECIPE, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600), 'w', encoding='utf-8') as f:
        json.dump(x, f, ensure_ascii=False)


def risky(step):
    return bool(RISKY.search(step['text'])) and not SAFE.search(step['text'])


def check(path, kind):
    """받은 파일이 그 종류가 맞는지. 아니면 까닭을 알립니다."""
    miss, head = None, []
    for _, rows in files.read_sheets(path):
        body, lack = incoming.rows_of(rows, kind)
        if body is not None:
            return
        if miss is None or len(lack) < len(miss):
            miss, head = lack, max(rows[:20], key=lambda r: sum(bool(str(x).strip()) for x in r), default=[])
    raise files.Bad('모자란 열: ' + ', '.join(miss or []) + ' / 파일에 있는 열: ' + ', '.join(str(x).strip() for x in head if str(x).strip())[:400])


class Web:
    """수집 프로그램이 켜져 있는 동안 창 하나를 열어 둡니다. 창을 닫으면 로그인이 풀리는 사이트가 있습니다."""
    def __init__(self, folder):
        self.folder, self.pw, self.ctx, self.pages = Path(folder), None, None, {}
        self.rec, self.last, self.got = {}, None, []

    def open(self):
        if self.ctx:
            try:
                self.ctx.cookies('https://example.com')
                return
            except Exception:       # 사람이 창을 닫은 경우
                self.ctx, self.pages = None, {}
        from playwright.sync_api import sync_playwright
        self.pw = self.pw or sync_playwright().start()
        PROFILE.mkdir(mode=0o700, parents=True, exist_ok=True)
        exe, why = os.environ.get('VERTIC_BROWSER'), None
        for how in ([{'executable_path': exe}] if exe else [{'channel': 'chrome'}, {'channel': 'msedge'}]):
            try:
                self.ctx = self.pw.chromium.launch_persistent_context(str(PROFILE), headless=bool(os.environ.get('VERTIC_HEADLESS')), accept_downloads=True, no_viewport=True, **how)
                break
            except Exception as e:
                why = e
        if not self.ctx:
            raise Need('크롬을 열지 못했습니다. 크롬을 설치하고 이 프로그램을 하나만 켜 주세요. (' + str(why).splitlines()[0][:120] + ')')
        self.ctx.expose_binding('vtClick', self.click)
        self.ctx.add_init_script(JS)
        self.ctx.on('page', self.watch)
        for p in self.ctx.pages:
            self.watch(p)

    def watch(self, page):
        page.on('download', lambda d: self.got.append(d))
        page.on('domcontentloaded', lambda p: self.rec.__setitem__(p, {'url': p.url, 'steps': [], 'at': time.time()}))

    def click(self, source, step):
        r = self.rec.setdefault(source['page'], {'url': source['page'].url, 'steps': [], 'at': time.time()})
        now = time.time()
        r['steps'].append({**step, 'wait': round(min(now - r['at'], 15), 1), 'frame': '' if source['frame'] == source['page'].main_frame else source['frame'].url.split('?')[0]})
        r['at'], self.last = now, r

    def take(self, d, kind):
        """받은 파일을 확인한 뒤에만 입고 폴더의 파일과 바꿉니다."""
        ext = Path(d.suggested_filename).suffix.lower()
        room = self.folder / '입고'
        room.mkdir(parents=True, exist_ok=True)
        tmp = room / f'.{kind}{ext}'
        d.save_as(tmp)
        try:
            check(tmp, kind)
            for old in ('.xlsx', '.csv'):
                if old != ext and (room / f'auto_{kind}{old}').exists():
                    (room / f'auto_{kind}{old}').unlink()
            os.replace(tmp, room / f'auto_{kind}{ext}')
        finally:
            if tmp.exists():
                tmp.unlink()

    def teach(self, kind, limit=1200):
        """사람이 로그인하고 다운로드를 누르는 것을 한 번 지켜봅니다. 탭을 닫으면 건너뜁니다."""
        name, url = SITES[kind]
        self.open()
        page = self.ctx.new_page()
        self.last, self.got = None, []
        page.goto(url, wait_until='domcontentloaded')
        page.bring_to_front()
        print(f'\n[{name}] 열린 크롬 창에서 로그인한 뒤, 엑셀 다운로드를 한 번 눌러 주세요.\n  단추는 마우스로 누르고, 기간은 날짜 대신 「최근 3개월」 같은 단추로 골라 주세요.\n  건너뛰려면 그 탭을 닫으세요.', flush=True)
        end = time.time() + limit
        while time.time() < end:
            if page.is_closed():
                raise Need('건너뛰었습니다')
            page.wait_for_timeout(300)
            if self.got:
                break
        else:
            raise Need('다운로드가 없어 설정을 마치지 못했습니다')
        if not self.last or not self.last['steps']:
            raise Need('누른 단추를 읽지 못했습니다. 다시 설정해 주세요')
        bad = [s['text'] for s in self.last['steps'] if risky(s)]
        if bad:
            raise Need(f'「{bad[0]}」 단추가 섞여 있어 기억하지 않았습니다. 화면을 새로고침한 뒤 조회와 다운로드만 눌러 주세요')
        recipe = {'url': self.last['url'], 'steps': list(self.last['steps'])}
        store({**load(), kind: recipe})
        self.pages[kind] = page
        self.take(self.got[0], kind)

    def find(self, page, step):
        frame = page.main_frame
        if step['frame']:
            frame = next((f for f in page.frames if f.url.split('?')[0] == step['frame']), None)
            if not frame:
                return None
        if step['id'] and frame.locator('#' + step['id']).count() == 1:
            return frame.locator('#' + step['id'])
        if step['text']:
            same = frame.evaluate_handle(r"""([tag, text, nth]) => { const say = el => (el.innerText || el.value && el.type !== 'text' && el.type !== 'password' && el.value || el.title || el.getAttribute('aria-label') || '').replace(/\s+/g, ' ').trim().slice(0, 60);
              const all = [...document.querySelectorAll(tag)].filter(x => say(x) === text); return all[nth] || all[0] || null }""", [step['tag'], step['text'], step['nth']]).as_element()
            if same:
                return same
        box = frame.locator(step['path'])
        if box.count() != 1:
            return None
        now = box.evaluate("el => (el.innerText || el.value || el.title || '').replace(/\\s+/g, ' ').trim().slice(0, 60)")
        return None if risky({'text': now}) else box      # 자리만 같고 하는 일이 바뀐 단추는 누르지 않습니다

    def replay(self, kind, recipe):
        name = SITES[kind][0]
        self.open()
        page = self.pages.get(kind)
        if not page or page.is_closed():
            page = self.pages[kind] = self.ctx.new_page()
        self.got = []
        agree = lambda d: d.accept() if d.type == 'alert' or re.search('다운|내려받|엑셀|download', d.message, re.I) and not re.search('결제|주문하|발주하|삭제|취소하', d.message) else d.dismiss()
        page.on('dialog', agree)
        try:
            page.goto(recipe['url'], wait_until='domcontentloaded', timeout=60000)
            page.wait_for_timeout(1500)
            for step in recipe['steps']:
                if risky(step):
                    raise Need('기억한 순서에 다운로드가 아닌 단추가 있습니다. 다시 설정해 주세요')
                page.wait_for_timeout(step['wait'] * 1000)
                end, box = time.time() + 30, None
                while time.time() < end:
                    if self.got or page.locator('input[type=password]:visible').count():
                        break
                    box = self.find(page, step)
                    if box and box.is_visible() and box.is_enabled():
                        break
                    box = None
                    page.wait_for_timeout(500)
                if self.got:
                    break
                if page.locator('input[type=password]:visible').count():
                    page.bring_to_front()
                    raise Need('로그인이 풀렸습니다. 열린 크롬 창에서 다시 로그인해 주세요')
                if not box:
                    raise Need(f"「{step['text'] or '단추'}」 단추를 찾지 못했습니다. 로그인을 확인하고, 화면이 바뀌었으면 다시 설정해 주세요")
                box.click(timeout=10000)
            end = time.time() + 60
            while not self.got and time.time() < end:
                page.wait_for_timeout(500)
            if not self.got:
                raise Need('다운로드가 시작되지 않았습니다')
            self.take(self.got[-1], kind)
        finally:
            page.remove_listener('dialog', agree)

    def close(self):
        try:
            if self.ctx:
                self.ctx.close()
            if self.pw:
                self.pw.stop()
        except Exception:
            pass
        self.ctx = self.pw = None


def setup(web):
    """처음 한 번. 끝난 사이트만 자동으로 받습니다."""
    for kind, (name, _) in SITES.items():
        try:
            web.teach(kind)
            print(f'  [{name}] 받았습니다. 앞으로 자동으로 받습니다.', flush=True)
        except Need as e:
            print(f'  [{name}] {e}.', flush=True)
        except files.Bad as e:
            print(f'  [{name}] 누르는 순서는 기억했지만 파일을 읽지 못했습니다. {e}', flush=True)
        except Exception as e:
            print(f'  [{name}] 설정하지 못했습니다. ({type(e).__name__}: {str(e).splitlines()[0][:120]})', flush=True)


def due(kind, folder):
    seen = [p.stat().st_mtime for p in (Path(folder) / '입고').glob(f'auto_{kind}.*')]
    return not seen or time.time() - max(seen) > EVERY


def run(web):
    """[[이름, 까닭]]. 실패해도 앞서 받은 파일은 그대로 둡니다."""
    note = []
    for kind, recipe in load().items():
        if kind not in SITES or not due(kind, web.folder):
            continue
        name = SITES[kind][0]
        try:
            web.replay(kind, recipe)
            print(f'  [입고] {name} 파일을 받았습니다.', flush=True)
        except (Need, files.Bad) as e:
            note.append([name + ' 자동 받기', str(e)])
        except Exception as e:
            note.append([name + ' 자동 받기', f'받지 못했습니다. 다음 수집 때 다시 해 봅니다({type(e).__name__})'])
    return note
