"""Schließt die Seite mitten in der Arbeit und prüft, ob die Antwort beim nächsten Öffnen da ist.
Echter lokaler Server, weil page.route den Service Worker nicht erreicht. Kein echter Key."""
import http.server, json, pathlib, sys, tempfile, threading, time
from concurrent.futures import ThreadPoolExecutor
from playwright.sync_api import sync_playwright
ROOT = pathlib.Path(__file__).resolve().parent.parent

def server(plan, price='0'):
    """plan: Modell -> (Sekunden bis Antwort, Status, Sekunden Schreibzeit)"""
    seen = []
    class H(http.server.SimpleHTTPRequestHandler):
        def __init__(s, *a): super().__init__(*a, directory=str(ROOT))
        def log_message(s, *a): pass
        def cors(s, code, typ):
            s.send_response(code); s.send_header('content-type', typ)
            for k in ('origin', 'headers'): s.send_header('access-control-allow-' + k, '*' if k == 'origin' else 'authorization,content-type')
            s.end_headers()
        def do_OPTIONS(s): s.cors(200, 'text/plain')
        def do_GET(s):
            if s.path.endswith('/models'):
                s.cors(200, 'application/json'); return s.wfile.write(json.dumps({'data': [{'id': m, 'name': m, 'created': 1, 'pricing': {'prompt': price, 'completion': price}} for m in plan]}).encode())
            if s.path.split('?')[0] == '/':
                s.send_response(200); s.send_header('content-type', 'text/html; charset=utf-8'); s.end_headers()
                return s.wfile.write((ROOT / 'index.html').read_text().replace('connect-src https:', 'connect-src *').replace('https://openrouter.ai/api', f'http://{s.headers["host"]}/api').encode())
            super().do_GET()
        def do_POST(s):
            q = json.loads(s.rfile.read(int(s.headers['content-length']))); m = q['model']; seen.append(m)
            wait, code, write = plan.get(m, (0, 503, 0)); time.sleep(wait)
            try:
                if code in ('leer', 'denkt', 'json'):
                    if code == 'json': s.cors(200, 'application/json'); return s.wfile.write(json.dumps({'choices': [{'message': {'content': m + '9'}}]}, indent=1).encode())
                    s.cors(200, 'text/event-stream'); d = {'reasoning': 'hm'} if code == 'denkt' else {}
                    return s.wfile.write(('data: ' + json.dumps({'choices': [{'delta': d}]}) + '\n\ndata: [DONE]\n\n').encode())
                if code != 200: s.cors(code, 'application/json'); s.wfile.write(b'{"error":{"message":"Limit"}}'); return
                s.cors(200, 'text/event-stream')
                for i in range(10):
                    s.wfile.write(('data: ' + json.dumps({'choices': [{'delta': {'content': f'{m}{i} '}}]}) + '\n\n').encode()); s.wfile.flush(); time.sleep(write / 10)
                s.wfile.write(b'data: [DONE]\n\n')
            except OSError: seen.append('abgebrochen')
    srv = http.server.ThreadingHTTPServer(('127.0.0.1', 0), H); threading.Thread(target=srv.serve_forever, daemon=True).start()
    return f'http://127.0.0.1:{srv.server_port}', seen

A, B, C, R = 'google/gemma-4-26b-a4b-it:free', 'google/gemma-4-31b-it:free', 'z-ai/glm-5.3:free', 'openrouter/free'
def plan(**k):
    ok = (1, 200, 1); d = {A: ok, B: ok, C: ok, R: ok}
    d.update({dict(a=A, b=B, c=C, r=R)[x]: v for x, v in k.items()}); return d
# Name: (Plan, Modell, schließen nach s oder None, zu lassen für s, erwarteter Text, höchstens s bis zur Antwort)
CLOSE = {'zu beim Schreiben': (plan(a=(0, 200, 5)), 'auto', 2, 6, A + '9', 0),
         'zu vor dem ersten Wort': (plan(a=(4, 200, 1)), A, 1, 7, A + '9', 0),
         'lange zu': (plan(a=(5, 200, 35)), A, 1, 42, A + '9', 0),
         'Limit leer nach dem Schließen': (plan(a=(3, 429, 0)), 'auto', 1, 8, B + '9', 0),
         'gestört nach dem Schließen': (plan(a=(3, 503, 0), b=(0, 503, 0)), 'auto', 1, 9, C + '9', 0),
         'Modell hängt nach dem Schließen': (plan(a=(90, 200, 0)), 'auto', 1, 38, B + '9', 0),
         'Boss: zu beim Planen': (plan(a=(6, 200, 1), b=(6, 200, 1), c=(6, 200, 1)), 'boss', 1, 1, 'free9', 40)}
OPEN = {'leere Antwort: nächstes Modell': (plan(a=(0, 'leer', 0)), 'auto', None, 0, B + '9', 8),
        'drei leer: Reserve springt ein': (plan(a=(0, 'leer', 0), b=(0, 'denkt', 0), c=(0, 'leer', 0)), A, None, 0, 'free9', 10),
        'normales JSON statt Stream': (plan(a=(0, 'json', 0)), A, None, 0, A + '9', 6),
        'schnell': (plan(), 'auto', None, 0, A + '9', 5),
        'erstes Modell hängt': (plan(a=(90, 200, 0)), 'auto', None, 0, B + '9', 14),
        'zwei Modelle hängen': (plan(a=(90, 200, 0), b=(90, 200, 0)), 'auto', None, 0, C + '9', 28),
        'fest gewählt, hängt': (plan(a=(90, 200, 0)), A, None, 0, 'free9', 27),
        'beide langsam, erstes gewinnt': (plan(a=(10, 200, 1), b=(20, 200, 1)), 'auto', None, 0, A + '9', 15)}
def run(item):
    name, (pl, model, close, away, want, limit) = item; url, seen = server(pl)
    with sync_playwright() as p:
        b = p.chromium.launch(); c = b.new_context(viewport={'width': 390, 'height': 800}); g = c.new_page(); errs = []
        g.on('pageerror', lambda x: errs.append(str(x))); g.goto(url)
        g.evaluate("s=>localStorage.setItem('ds-set',JSON.stringify(s))", dict(v=2, noteAsked=True, keys={'or': 'sk-or-1'}, model=model))
        g.evaluate('navigator.serviceWorker.ready'); g.reload(); g.wait_for_timeout(700)
        g.fill('#in', 'Hey'); g.click('#go'); n = 0
        if close:
            g.wait_for_timeout(close * 1000); g.close(); time.sleep(away); n = len(seen)
            g = c.new_page(); g.on('pageerror', lambda x: errs.append(str(x))); g.goto(url); g.wait_for_timeout(1000)
        t0 = time.time(); txt = lambda: g.inner_text('#msgs')
        while want not in txt() and time.time() - t0 < (limit + 25 if limit else 0): g.wait_for_timeout(200)
        dt = time.time() - t0; ok = want in txt() and not errs and (not limit or dt <= limit) and (limit or len(seen) == n)
        # Nach dem Ende darf nichts mehr laufen, und die Antwort steht nur einmal da
        if ok: g.wait_for_timeout(1500); ok = g.locator('#msgs .a').count() == 1 and g.locator('.busy').count() == 0
        t = txt(); b.close()
    return ok, f"{'OK    ' if ok else 'KAPUTT'} {name} ({dt:.0f} s) {[x.split('/')[-1] for x in seen]} {errs[:1] or ''} {'' if ok else repr(t[-150:])}"
def special(name):
    """Browser ganz beendet, Stopp-Knopf, Bezahl-Modell, App nur im Hintergrund"""
    kill, stop, paid, hid = (name == x for x in SPECIAL)
    pl = plan(a=(90, 200, 0)) if not kill else plan(a=(6, 200, 1))
    if paid: pl = {'openai/x': (90, 200, 0), 'openai/y': (1, 200, 1)}
    url, seen = server(pl, '0.000001' if paid else '0'); errs = []
    with sync_playwright() as p, tempfile.TemporaryDirectory() as d:
        def start():
            c = p.chromium.launch_persistent_context(d); g = c.new_page(); g.on('pageerror', lambda x: errs.append(str(x)))
            if hid: g.add_init_script("Object.defineProperty(document,'hidden',{get:()=>true})")
            g.goto(url); return c, g
        c, g = start()
        g.evaluate("s=>localStorage.setItem('ds-set',JSON.stringify(s))", dict(v=2, noteAsked=True, keys={'or': 'sk-or-1'}, model='openai/x' if paid else 'auto', paidOr=paid))
        g.evaluate('navigator.serviceWorker.ready'); g.reload(); g.wait_for_timeout(700); g.fill('#in', 'Hey'); g.click('#go'); g.wait_for_timeout(2000)
        if kill: c.close(); time.sleep(1); c, g = start(); g.wait_for_timeout(22000); ok = A + '9' in g.inner_text('#msgs') and len(seen) >= 2
        if stop: g.click('#go'); g.wait_for_timeout(500); g.reload(); g.wait_for_timeout(2500); ok = len(seen) == 1 and 'fehlt noch' in g.inner_text('#msgs')
        if paid: g.wait_for_timeout(20000); ok = len(seen) == 1
        if hid: g.wait_for_timeout(13000); ok = B + '9' in g.inner_text('#msgs')
        t = g.inner_text('#msgs'); c.close()
    ok = ok and not errs
    return ok, f"{'OK    ' if ok else 'KAPUTT'} {name} {[x.split('/')[-1] for x in seen]} {errs[:1] or ''} {'' if ok else repr(t[-150:])}"
SPECIAL = ['Browser beendet: wird nachgeholt', 'Stopp bleibt gestoppt', 'Bezahl-Modell: nie doppelt', 'App im Hintergrund, Modell hängt']
if __name__ == '__main__':
    with ThreadPoolExecutor(6) as ex: x = ex.map(run, {**CLOSE, **OPEN}.items()); y = ex.map(special, SPECIAL); res = [*x, *y]
    print(*[r[1] for r in res], sep='\n'); sys.exit(not all(r[0] for r in res))
