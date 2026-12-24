/* Hintergrund-Helfer: liest eine Antwort zu Ende, auch wenn die Seite zu ist.
   Gespeichert wird nur der Antworttext auf diesem Gerät, nie ein Key. */
const open = () => new Promise((ok, no) => {
  const r = indexedDB.open('ki-chat', 1);
  r.onupgradeneeded = () => r.result.createObjectStore('jobs', { keyPath: 'chat' });
  r.onsuccess = () => ok(r.result); r.onerror = () => no(r.error);
});
const put = async job => { const db = await open(); await new Promise((ok, no) => { const t = db.transaction('jobs', 'readwrite'); t.objectStore('jobs').put(job); t.oncomplete = ok; t.onerror = () => no(t.error); }); db.close(); };
const del = async chat => { const db = await open(); await new Promise(ok => { const t = db.transaction('jobs', 'readwrite'); t.objectStore('jobs').delete(chat); t.oncomplete = t.onerror = ok; }); db.close(); };
const jobs = new Map();

self.addEventListener('install', () => self.skipWaiting());
self.addEventListener('activate', e => e.waitUntil(self.clients.claim()));

const kill = j => { j.dead = true; j.ctl?.abort(); };
self.addEventListener('message', e => {
  const m = e.data || {};
  if (m.stop) { const j = jobs.get(m.stop); if (j) kill(j); }
  if (m.halt) for (const j of jobs.values()) if (j.chat === m.halt) kill(j);
  if (m.clear) e.waitUntil(del(m.clear));
});

self.addEventListener('fetch', e => {
  const url = new URL(e.request.url);
  if (e.request.method !== 'POST' || !url.hash.startsWith('#ki=')) return;
  let info; try { info = JSON.parse(decodeURIComponent(url.hash.slice(4))); } catch { return; }
  url.hash = '';
  const job = { chat: info.chat, dead: false, owner: false }; jobs.set(info.try, job);
  let answer; e.respondWith(new Promise(r => answer = r));
  e.waitUntil(work(e, url.href, info, job, answer).catch(() => {}).finally(() => { answer(Response.error()); jobs.delete(info.try); }));
});

/* Solange die Seite offen ist, entscheidet sie über Ersatzmodelle. Ist sie zu, macht der Helfer selbst weiter. */
const txt = x => Array.isArray(x) ? x.map(t => t?.type === 'text' || typeof t === 'string' ? t.text ?? t : '').join('') : typeof x === 'string' ? x : '';
const QUIET = 25000, AGAIN = [402, 404, 408, 429, 500, 502, 503, 504, 524, 529];
async function work(e, url, info, job, answer) {
  const body = JSON.parse(await e.request.text()), headers = new Headers(), next = info.next || [];
  for (const [k, v] of e.request.headers) if (/^(authorization|content-type|anthropic-|x-api-key)/i.test(k)) headers.set(k, v);
  const gone = async () => !(await self.clients.get(e.clientId));
  /* Vom Handy eingefroren zählt auch als zu: versteckt und lange nichts passiert */
  const frozen = async () => (await self.clients.get(e.clientId))?.visibilityState === 'hidden';
  let solo = false;
  /* Laufen zwei Modelle um die Wette, darf nur das schreiben, das zuerst Text hat */
  const others = () => [...jobs.values()].filter(j => j !== job && j.chat === info.chat && !j.dead);
  let text = '', think = 0, err = '', via = info.via;
  const save = done => job.dead || others().some(j => j.owner) ? null : put({ chat: info.chat, try: info.try, p: info.p, via, text, think, done, err, at: Date.now() });
  await save(false);
  for (let i = 0; i <= next.length; i++) {
    if (i) { const { via: v, ...rest } = next[i - 1]; via = v; delete body.reasoning; Object.assign(body, rest); err = ''; }
    const ctl = job.ctl = new AbortController(); let quiet = Date.now(), again = true;
    const beat = setInterval(async () => { await save(false); const t = Date.now() - quiet; if (t > QUIET && await gone()) ctl.abort(); else if (t > QUIET * 3 && await frozen()) { solo = true; ctl.abort(); } }, 5000);
    try {
      const res = await fetch(url, { method: 'POST', headers, body: JSON.stringify(body), signal: ctl.signal });
      if (!res.ok || !res.body) { again = AGAIN.includes(res.status); err = 'Fehler ' + res.status; answer(res); }
      else {
        const [mine, page] = i ? [res.body] : res.body.tee();
        if (page) answer(new Response(page, { status: res.status, headers: { 'Content-Type': res.headers.get('Content-Type') || 'text/event-stream' } }));
        const line = l => { l = l.trim(); if (!l.startsWith('data:')) return; l = l.slice(5).trim(); if (!l || l === '[DONE]') return;
          let j; try { j = JSON.parse(l); } catch { return; }
          if (j.error) err = String(j.error.message || 'Fehler');
          const d = j.choices?.[0]?.delta || j.choices?.[0]?.message || {}, x = txt(d.content); if (d.reasoning || d.reasoning_content) { think++; quiet = Date.now(); }
          if (x) { if (!job.owner) { if (others().some(o => o.owner)) return kill(job); job.owner = true; } text += x; quiet = Date.now(); } };
        const rd = mine.getReader(), dec = new TextDecoder(); let buf = '', all = '', last = 0;
        for (;;) {
          const { value, done } = await rd.read(); if (done || job.dead) break;
          const part = dec.decode(value, { stream: true }); if (all.length < 2e5) all += part; buf += part; const q = buf.split('\n'); buf = q.pop(); q.forEach(line);
          if (text && Date.now() - last > 900) { last = Date.now(); await save(false); }
        }
        line(buf);
        if (!text && all.trimStart().startsWith('{')) line('data:' + all.replace(/\n/g, ' '));
      }
    } catch { err = err || 'abgebrochen'; answer(Response.error()); }
    finally { clearInterval(beat); }
    if (job.dead) return;
    if (text) break;
    if (!solo && !(await gone())) return;
    /* Ein anderes Modell ist für diesen Chat noch dran */
    if (others().length) return;
    if (!again) break;
  }
  await save(true);
  const seen = (await self.clients.matchAll({ type: 'window' })).some(c => c.visibilityState === 'visible');
  if (!seen && info.note && self.Notification?.permission === 'granted')
    await self.registration.showNotification(text && !err ? 'Deine Antwort ist da' : 'Antwort unterbrochen', { body: 'Tippe, um sie zu lesen.', icon: 'icon-192.png', badge: 'icon-192.png', tag: 'ki-' + info.chat, data: info.chat });
}

self.addEventListener('notificationclick', e => {
  e.notification.close(); const chat = e.notification.data;
  e.waitUntil((async () => {
    const [c] = await self.clients.matchAll({ type: 'window', includeUncontrolled: true });
    if (c) { c.postMessage({ open: chat }); return c.focus(); }
    return self.clients.openWindow('./#c' + chat);
  })());
});
