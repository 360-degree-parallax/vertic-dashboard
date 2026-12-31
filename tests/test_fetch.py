"""가짜 사이트에서 사람이 한 번 누른 순서를 기억해 다시 받는지 봅니다. playwright가 없으면 건너뜁니다."""
import csv, http.server, io, os, sys, tempfile, threading, time, unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / 'src'), str(ROOT / 'pc')]
TMP = tempfile.TemporaryDirectory()
CHROME = os.environ.get('VERTIC_BROWSER') or '/opt/pw-browsers/chromium'
try:
    import playwright  # noqa: F401
    READY = Path(CHROME).exists()
except ImportError:
    READY = False

SITE = {'ok': set(), 'n': 0, 'ordered': 0, 'mode': ''}
WING = ['옵션 ID', '입고요청 ID', '입고일 (EDD)', '입고요청수량', '센터입고수량']


class Site(http.server.BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def do_GET(self):
        def out(body, kind='text/html; charset=utf-8', **h):
            body = body if isinstance(body, bytes) else body.encode()
            self.send_response(200)
            self.send_header('Content-Type', kind)
            for k, v in h.items():
                self.send_header(k.replace('_', '-'), v)
            self.end_headers()
            self.wfile.write(body)
        path, cookie = self.path.split('?')[0], self.headers.get('Cookie') or ''
        if path == '/order':
            SITE['ordered'] += 1
            return out('주문됨')
        if path == '/enter':
            SITE['ok'].add('x')
            return out('<script>location="/home"</script>', Set_Cookie='s=x')
        if 's=x' not in cookie or 'x' not in SITE['ok']:
            return out('<input id=u><input type=password id=p><button onclick="location=\'/enter\'">로그인</button>')
        if path == '/file':
            SITE['n'] += 1
            f = io.StringIO()
            head = WING if SITE['mode'] != 'columns' else ['다른 열', '수량']
            csv.writer(f).writerows([head, ['11', f"r{SITE['n']}", '20260312', 50, 0]])
            return out(b'\xef\xbb\xbf' + f.getvalue().encode(), 'text/csv', Content_Disposition='attachment; filename="in.csv"')
        if path == '/list':     # 새로 만든 파일이 늦게 나타나는 목록
            return out('<button onclick="setTimeout(()=>{b.style.display=\'inline\'},700)">엑셀 다운로드 요청</button> <a id=b style="display:none" href="#" onclick="if(confirm(\'엑셀을 다운로드할까요?\'))window.open(\'/file\');return false">내려받기</a>')
        out('<ul><li><a href="#" onclick="m.innerHTML=\'<button onclick=&quot;f.style.display=\\\'block\\\'&quot;>최근 3개월</button><iframe id=f style=&quot;display:none;width:600px&quot; src=/list></iframe>\';return false">입고 관리</a></li></ul><div id=m></div>'
            + ('' if SITE['mode'] != 'order' else '') + '<button onclick="fetch(\'/order\')">주문하기</button>')


@unittest.skipUnless(READY, 'playwright 없음')
class Fetch(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.web = http.server.ThreadingHTTPServer(('127.0.0.1', 0), Site)
        threading.Thread(target=cls.web.serve_forever, daemon=True).start()
        os.environ.update(VERTIC_KEYS=TMP.name + '/keys/collector.json', VERTIC_HEADLESS='1', VERTIC_BROWSER=CHROME, VERTIC_WING=f'http://127.0.0.1:{cls.web.server_port}/home')
        import fetch
        cls.f = fetch

    @classmethod
    def tearDownClass(cls):
        cls.web.shutdown()

    def person(self, w, order=False):
        """사람 대신 누릅니다. teach가 기다리는 동안 차례로 진행합니다."""
        page, steps = w.ctx.pages[-1], []

        def confirm(d):
            d.accept()
        page.on('dialog', confirm)
        page.fill('#u', 'secret-id')
        page.fill('#p', 'secret-pw')
        page.get_by_text('로그인').click()
        page.get_by_text('입고 관리').click()
        if order:
            page.get_by_text('주문하기').click()
        page.get_by_text('최근 3개월').click()
        frame = page.frame_locator('iframe')
        frame.get_by_text('엑셀 다운로드 요청').click()
        frame.get_by_text('내려받기').click()
        page.remove_listener('dialog', confirm)

    def teach(self, w, **k):
        real, once = self.f.print if hasattr(self.f, 'print') else print, []

        def spy(*a, **kw):
            if '열린 크롬 창' in str(a[0]) and not once:
                once.append(1)
                self.person(w, **k)
        self.f.print = spy
        try:
            w.teach('wing', 20)
        finally:
            self.f.print = real

    def test_learn_and_repeat(self):
        w = self.f.Web(TMP.name)
        got = Path(TMP.name) / '입고/auto_wing.csv'
        try:
            with self.assertRaisesRegex(self.f.Need, '주문하기'):
                self.teach(w, order=True)
            self.assertFalse(self.f.load())
            before = SITE['ordered']
            SITE['ok'].clear()
            self.teach(w)
            text = self.f.RECIPE.read_text(encoding='utf-8')
            self.assertEqual([s['text'] for s in self.f.load()['wing']['steps']], ['입고 관리', '최근 3개월', '엑셀 다운로드 요청', '내려받기'])
            self.assertNotIn('secret', text)
            first = got.read_text(encoding='utf-8-sig')
            self.assertEqual(self.f.run(w), [])             # 방금 받았으면 다시 받지 않습니다
            old = time.time() - 9 * 3600
            os.utime(got, (old, old))
            self.assertEqual(self.f.run(w), [])
            second = got.read_text(encoding='utf-8-sig')
            self.assertNotEqual(first, second)
            self.assertLess(time.time() - got.stat().st_mtime, 60)
            os.utime(got, (old, old))
            SITE['mode'] = 'columns'
            self.assertIn('모자란 열', self.f.run(w)[0][1])
            self.assertEqual(got.read_text(encoding='utf-8-sig'), second)
            SITE['mode'] = ''
            SITE['ok'].clear()
            self.assertIn('로그인이 풀렸습니다', self.f.run(w)[0][1])
            self.assertEqual(got.read_text(encoding='utf-8-sig'), second)
            self.assertEqual(SITE['ordered'], before)
            w.ctx.close()                                    # 사람이 창을 닫아도 다시 엽니다
            self.assertIn('로그인이 풀렸습니다', self.f.run(w)[0][1])
        finally:
            w.close()


if __name__ == '__main__':
    unittest.main()
