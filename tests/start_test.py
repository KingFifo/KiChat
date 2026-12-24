"""Startet die Seite mit vielen gespeicherten Einstellungen und schickt je eine Nachricht.
Vor jedem Upload laufen lassen:  pip install playwright && playwright install chromium && python3 tests/start_test.py
Benutzt keinen echten Key, alle Antworten sind simuliert."""
import functools, http.server, json, pathlib, sys, threading
from playwright.sync_api import sync_playwright

ROOT = pathlib.Path(__file__).resolve().parent.parent
class Quiet(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *a): pass
srv = http.server.ThreadingHTTPServer(('127.0.0.1', 0), functools.partial(Quiet, directory=str(ROOT)))
threading.Thread(target=srv.serve_forever, daemon=True).start()
URL = f'http://127.0.0.1:{srv.server_port}/'
CORS = {'access-control-allow-origin': '*', 'access-control-allow-headers': '*'}
MODELS = {'data': [{'id': i, 'name': n, 'created': 1, 'pricing': {'prompt': p, 'completion': p}} for i, n, p in [
    ('z-ai/glm-5.3:free', 'Z.ai: GLM 5.3 (free)', '0'), ('google/gemma-4-31b-it:free', 'Google: Gemma 4 31B (free)', '0'),
    ('google/gemma-4-26b-a4b-it:free', 'Google: Gemma 4 26B (free)', '0'), ('anthropic/claude-opus-5.6', 'Anthropic: Claude Opus 5.6', '0.000004')]]}

def api(route):
    q = route.request
    if q.url.endswith('/models'): return route.fulfill(headers=CORS, json=MODELS)
    if q.method == 'OPTIONS': return route.fulfill(headers=CORS)
    if not q.post_data_json.get('stream'): return route.fulfill(headers=CORS, json={'choices': [{'message': {'content': '{"team":[]}'}}]})
    route.fulfill(headers={**CORS, 'content-type': 'text/event-stream'}, body='data: ' + json.dumps({'choices': [{'delta': {'content': 'Hi!'}}]}) + '\n\ndata: [DONE]\n\n')

OR2 = [{'id': 'or~2', 'name': 'Zwei', 'base': 'https://openrouter.ai/api/v1', 'models': [], 'paid': True}]
CL = [{'id': 'claude', 'name': 'Claude 1', 'base': 'https://api.anthropic.com/v1', 'models': ['claude-opus-5-6']}]
CASES = {'erster Besuch': None, 'Auto-Wahl': dict(model='auto'), 'fest: Zufällig gratis': dict(model='openrouter/free', think=True, color='8'),
         'fest: Gemma': dict(model='google/gemma-4-31b-it:free'), 'Modell gibt es nicht mehr': dict(model='gibts/nicht'), 'Boss, dunkel': dict(model='boss', mode='dunkel'),
         'Claude direkt': dict(model='claude::claude-opus-5-6', apis=CL), 'zweiter Key, bezahlt': dict(model='or~2::anthropic/claude-opus-5.6', apis=OR2),
         'API gelöscht': dict(model='weg::x'), 'uralte Einstellungen': dict(model='ds|deepseek-chat')}
bad = 0
with sync_playwright() as p:
    b = p.chromium.launch()
    for name, st in CASES.items():
        g = b.new_context(service_workers='block', viewport={'width': 390, 'height': 800}).new_page(); errs = []
        g.on('pageerror', lambda x: errs.append(str(x)))
        for u in ('https://openrouter.ai/**', 'https://api.anthropic.com/**'): g.route(u, api)
        g.goto(URL)
        if st: g.evaluate("s=>{localStorage.setItem('ds-set',JSON.stringify({v:2,noteAsked:true,keys:{or:'sk-or-1','or~2':'sk-or-2',claude:'k'},...s}));localStorage.setItem('ds-chats',JSON.stringify([{id:5,msgs:[{role:'user',content:'alt'}],draft:{t:'halb'}}]))}", st)
        g.reload(); g.wait_for_timeout(700)
        ok = g.locator('#go svg').count() == 1 and g.locator('#msgs > *').count() > 0
        if ok and st:
            g.fill('#in', 'Hey'); g.click('#go'); g.wait_for_timeout(1600)
            ok = 'Hi!' in g.inner_text('#msgs')
            g.click('#mbtn'); g.wait_for_timeout(300); ok = ok and g.locator('#pick .dep').count() > 0
        ok = ok and not errs; bad += not ok
        print('OK    ' if ok else 'KAPUTT', name, errs[:1] or '')
sys.exit(bool(bad))
