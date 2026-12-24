"""Prüft die Oberfläche: kleine Handys, Hüte, Suche, Ideen, Text-Darstellung (auch gegen eingeschleustes HTML)."""
import functools, http.server, json, pathlib, sys, threading
from playwright.sync_api import sync_playwright
ROOT = pathlib.Path(__file__).resolve().parent.parent
class Quiet(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *a): pass
srv = http.server.ThreadingHTTPServer(('127.0.0.1', 0), functools.partial(Quiet, directory=str(ROOT)))
threading.Thread(target=srv.serve_forever, daemon=True).start()
URL = f'http://127.0.0.1:{srv.server_port}/'
EVIL = '''## Titel <img src=x onerror=window.pwned=1>
| A | <script>window.pwned=1</script> |
|---|---|
| 1 | [x](javascript:alert(1)) |

> Zitat mit *schräg* und **fett**
[gut](https://example.com/a) [böse](https://e.com/"onmouseover="window.pwned=1) https://example.org/b.
---
```lua
local s = "<b>nicht fett</b>" -- <img src=x onerror=window.pwned=1>
```
```js
const a = 1 // hallo
```'''
res = []
def check(name, ok): res.append(ok); print('OK    ' if ok else 'KAPUTT', name)
with sync_playwright() as p:
    b = p.chromium.launch()
    for w, h in ((360, 640), (390, 800), (1200, 800)):
        g = b.new_context(service_workers='block', viewport={'width': w, 'height': h}).new_page(); errs = []
        g.on('pageerror', lambda x: errs.append(str(x))); g.route('https://openrouter.ai/**', lambda r: r.abort())
        g.goto(URL); g.wait_for_timeout(900); n = f' ({w}x{h})'
        top = g.locator('.spot').bounding_box()['y']; head = g.locator('header').bounding_box()
        check('Geist sichtbar' + n, top >= head['y'] + head['height'])
        check('nichts ragt seitlich raus' + n, g.evaluate('document.documentElement.scrollWidth<=innerWidth&&[...document.querySelectorAll("#f button:not([hidden]),.card")].every(e=>e.getBoundingClientRect().right<=innerWidth)'))
        check('Modellname passt' + n, g.evaluate('(e=>e.scrollWidth<=e.clientWidth)(document.querySelector("#mbtn span:last-of-type"))'))
        low = g.evaluate('(e=>e.getBoundingClientRect())(document.querySelector(".spot")).bottom')
        check('Geist verdeckt die Überschrift nicht' + n, low + 8 <= g.locator('#start h1').bounding_box()['y'])
        first = g.inner_text('.cards'); g.click('.more'); check('andere Ideen' + n, g.inner_text('.cards') != first)
        g.locator('.card').first.click(); check('Karte füllt das Feld' + n, len(g.input_value('#in')) > 10)
        check('keine Fehler' + n, not errs)
    # Vor dem Start der Seite ablegen, sonst überschreibt sie es beim Neuladen
    g = b.new_context(service_workers='block', viewport={'width': 390, 'height': 800}).new_page(); g.on('pageerror', lambda x: errs.append(str(x))); g.route('https://openrouter.ai/**', lambda r: r.abort())
    chats = [{'id': 1800000000000, 'at': None, 'msgs': [{'role': 'user', 'content': 'böse'}, {'role': 'assistant', 'content': EVIL, 's': 3}]}, {'id': 1, 'msgs': [{'role': 'user', 'content': 'Äpfel'}]}]
    g.add_init_script("if(!localStorage.getItem('ds-chats')){const c=%s;c[0].at=Date.now();localStorage.setItem('ds-chats',JSON.stringify(c));localStorage.setItem('ds-cur',c[0].id)}" % json.dumps(chats))
    g.goto(URL); g.wait_for_timeout(900)
    check('kein eingeschleustes HTML', g.evaluate('!window.pwned&&!document.querySelector("#msgs .txt img,#msgs .txt script,#msgs [onmouseover],#msgs [onerror]")'))
    check('Links nur https', g.evaluate('[...document.querySelectorAll("#msgs .txt a")].every(a=>a.href.startsWith("https://"))') and g.locator('#msgs .txt a').count() >= 2)
    check('Tabelle, Zitat, Linie, Farben', all(g.locator('#msgs ' + q).count() for q in ('table th', 'blockquote i', 'hr', '.t-k', '.t-s', '.t-c', '.t-n')))
    check('Code bleibt wörtlich', g.locator('#msgs code').filter(has_text='"<b>nicht fett</b>"').count() == 1)
    check('Datumsgruppen', g.locator('#list .group').all_text_contents() == ['Heute', 'Älter'])
    g.click('#menu')
    g.fill('#seek', 'äpf'); check('Suche', g.locator('#list .row').count() == 1)
    g.click('#set'); g.click('[data-hat=zauber]'); g.click('#snd'); g.reload(); g.wait_for_timeout(700); g.click('#menu'); g.click('#set')
    check('Hut und Töne gemerkt', g.get_attribute('[data-hat=zauber]', 'aria-pressed') == 'true' and not g.is_checked('#snd'))
    for k in g.eval_on_selector_all('[data-hat]', 'l=>l.map(b=>b.dataset.hat)'):
        g.click(f'[data-hat={k}]'); g.click('#ok'); g.click('#new'); g.wait_for_timeout(400); g.click('#menu'); g.click('#set')
    check('alle Hüte zeichnen ohne Fehler', not errs)
    b.close()
sys.exit(not all(res))
