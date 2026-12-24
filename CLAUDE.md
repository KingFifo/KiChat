# KiChat

KI-Chat als reine Webseite, ohne Server und ohne Build-Schritt. Online über GitHub Pages: https://kingfifo.github.io/KiChat/ (Branch `main`, Ordner `/`). Ein Push auf `main` ist nach etwa 1 Minute live.

## Regeln

- Antworte dem Nutzer auf Deutsch, kurz und locker. Er arbeitet oft nur am Handy (Android, Samsung).
- **Vor jedem Push:** `python3 tests/start_test.py`, `python3 tests/background_test.py` und `python3 tests/ui_test.py` (je etwa 1 Minute). Alle Fälle müssen `OK` sein.
- Das Repo ist öffentlich. Keine Keys, Chats oder persönlichen Daten einchecken. Keys gibt der Nutzer nur auf der Seite ein, nie im Chat.
- Keine externen Skripte einbinden. Die Seite speichert API-Keys, darum die strenge Content-Security-Policy oben in `index.html`.
- Alte `localStorage`-Daten müssen weiter funktionieren. Schlüssel nicht umbenennen.

## Dateien

| Datei | Inhalt |
|---|---|
| `index.html` | Alles: CSS, HTML, JavaScript |
| `sw.js` | Hintergrund-Helfer (Service Worker) |
| `logos/` | Logos der KI-Firmen, aus `@lobehub/icons-static-svg` |
| `tests/ui_test.py` | Kleine Handys, Hüte, Suche, Markdown (auch gegen eingeschleustes HTML) |
| `fonts/` | Schrift Fredoka (OFL), liegt selbst im Repo |
| `manifest.json`, `icon-*.png` | Für „Zum Startbildschirm hinzufügen“ |
| `tests/start_test.py` | Starttest mit simulierten Antworten |
| `tests/background_test.py` | Seite zu, Browser beendet, hängende Modelle, mit echtem lokalem Server |

## Aufbau von `index.html` (Skript, von oben nach unten)

- **Anbieter:** `P` (alle aktiven APIs), `PRE` (Vorlagen), `apis` (vom Nutzer hinzugefügt), `keys`. Mehrere Keys pro Anbieter heißen `groq`, `groq~2`. Modell-IDs: OpenRouter-Hauptkey ohne Vorsatz, sonst `api::modell`. Hilfen: `prov()`, `plain(id)`, `kind(p)`, `isOr(p)`.
- **Modellauswahl:** `models()`, `opts()`, `row()`. Rangliste aus `benchmarks` in OpenRouters `/models` (Intelligence Index von Artificial Analysis, sonst geschätzt, dann `~`).
- **Auto-Wahl:** `sense()` erkennt das Thema per Stichwort auf dem Gerät, `choose()` nimmt passende Modelle (`FIT`). Bei OpenRouter nur Gratis-Modelle.
- **Boss:** `lead()`: Boss plant, 1 bis 3 Modelle arbeiten gleichzeitig, Boss fasst zusammen.
- **Senden:** `send()` → `guard()` (Key-Sperre) → `ask(chat)` → `attempt()` je Modell. Zeitlimits in `LIMIT`. Schweigt ein Gratis-Modell, startet nach `LIMIT.race` ein zweites parallel, das erste mit Text gewinnt (`claim()`). Bei Bezahl-Modellen nie parallel. Träge Modelle merkt `lame()` 10 Minuten. Laufende Antworten in `runs`, eine pro Chat. Ein Key arbeitet nur in einem Chat gleichzeitig, weitere warten.
- **Limit leer:** bei 429 merkt `drain()` das Modell, `empty()` überspringt es. Tageslimit (`e.day`): anderen Anbieter nur per Knopf anbieten.
- **Hintergrund:** Anfragen mit `#ki=…` in der Adresse fängt `sw.js` ab, liest sie zu Ende und speichert den Text in IndexedDB (`ki-chat`/`jobs`). `recover()` übernimmt ihn beim nächsten Öffnen. Ist die Seite zu, probiert `sw.js` selbst die Ersatzmodelle aus `next`. Kam gar nichts an, fragt `missed()` neu (Merker `chat.wait`, höchstens zweimal).
- **Text:** `md()` baut HTML selbst. Alles geht zuerst durch `esc()`, Links nur `https:`. `paintCode()` färbt Code.
- **Leere Antworten:** Liefert ein Modell keinen Text, kommt das nächste dran, bei OpenRouter auch die übrigen Gratis-Modelle (höchstens 7).
- **Extras:** Himmel in `draw()` (Polarlicht, Sterne, Schnee), Hüte `HATS`/`wear()`, Sprüche `QUIPS`, Töne `play()`, Spracheingabe `#mic`. Einstellungen `hat`, `snd`, `snow` in `ds-set`.
- **Aussehen:** `paintMode()` (hell/dunkel), `paintHue()` (Farbe `--h`), `.flip` (Samsung-Aufhellung).
- **Geist:** Objekt `G`, Canvas `#gh`. `gstep()` ist die Physik (34 Punkte mit Federn, 120 Schritte/s), `gdraw()` zeichnet. Die Summe der inneren Kräfte muss null bleiben, sonst explodiert er.
- **Start:** letzte Zeilen, `booted=true`, dann `open(...)` und `recover()`.

`localStorage`: `ds-set` (Einstellungen und Keys), `ds-chats`, `ds-typed` (nicht gesendeter Text), `ds-cur`, `ds-cool`, `ds-lag`.

## Stolperfallen

- **Reihenfolge:** `models()` läuft schon beim Laden. Alles, was `row()`/`opts()` benutzt, muss **davor** mit `const`/`let` stehen. Genau das hat die Seite einmal komplett lahmgelegt (`Cannot access 'empty' before initialization`), aber nur mit fest gewähltem Modell.
- **Samsung-Browser** dunkelt helle Seiten zwangsweise ab. Das lässt sich per Code weder erkennen noch abschalten, daher der Schalter `.flip`.
- Playwrights `page.route` greift nicht bei Anfragen des Service Workers. In Tests `service_workers='block'` setzen oder einen echten lokalen Server nehmen.
- **Melious** erlaubt keine Aufrufe von fremden Webseiten (CORS). OpenRouter, Groq, Gemini, Mistral, DeepSeek, Cerebras, OpenAI und Claude erlauben sie.
- In Claude-Artifacts sind Anfragen an fremde Server gesperrt, darum GitHub Pages.

## Entscheidungen

- Mehrere eigene Keys sind erlaubt, gewechselt wird nur von Hand. Kein automatisches Durchwechseln von Keys desselben Anbieters, um Gratis-Limits zu umgehen.
- Bei Bezahl-Anbietern nie automatisch auf ein stärkeres, teureres Modell wechseln.

## Bekannte Grenzen

- Der Boss braucht die offene Seite, bis er die Schlussantwort schreibt. Sonst fängt er beim nächsten Öffnen neu an.
- Beendet Android den ganzen Browser, stoppt auch der Helfer. Die Frage wird beim nächsten Öffnen nachgeholt. Echtes Weiterlaufen ginge nur mit eigenem Server: Die Background Fetch API scheitert in Chromium am `Authorization`-Header (getestet).
- Chrome beendet den Helfer nach etwa 5 Minuten.
- Mit echten Keys und auf einem echten Handy wurde nur vom Nutzer getestet, sonst alles simuliert.
