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

self.addEventListener('message', e => {
  const m = e.data || {};
  if (m.stop) { const j = jobs.get(m.stop); if (j) { j.dead = true; j.ctl.abort(); } }
  if (m.clear) e.waitUntil(del(m.clear));
});

self.addEventListener('fetch', e => {
  const url = new URL(e.request.url);
  if (e.request.method !== 'POST' || !url.hash.startsWith('#ki=')) return;
  let info; try { info = JSON.parse(decodeURIComponent(url.hash.slice(4))); } catch { return; }
  url.hash = '';
  const job = { ctl: new AbortController(), dead: false }; jobs.set(info.try, job);
  let finish; e.waitUntil(new Promise(r => finish = r));
  e.respondWith((async () => {
    try {
      const body = await e.request.text(), headers = new Headers();
      for (const [k, v] of e.request.headers) if (/^(authorization|content-type|anthropic-|x-api-key)/i.test(k)) headers.set(k, v);
      const res = await fetch(url.href, { method: 'POST', headers, body, signal: job.ctl.signal });
      if (!res.ok || !res.body) { finish(); jobs.delete(info.try); return res; }
      const [mine, page] = res.body.tee();
      read(mine, info, job).catch(() => {}).finally(() => { jobs.delete(info.try); finish(); });
      return new Response(page, { status: res.status, headers: { 'Content-Type': res.headers.get('Content-Type') || 'text/event-stream' } });
    } catch (err) { finish(); jobs.delete(info.try); return Response.error(); }
  })());
});

async function read(stream, info, job) {
  const rd = stream.getReader(), dec = new TextDecoder();
  let buf = '', text = '', think = 0, last = 0, err = '';
  const save = done => put({ chat: info.chat, try: info.try, p: info.p, via: info.via, text, think, done, err, at: Date.now() });
  const line = l => { l = l.trim(); if (!l.startsWith('data:')) return; l = l.slice(5).trim(); if (!l || l === '[DONE]') return;
    try { const j = JSON.parse(l); if (j.error) err = String(j.error.message || 'Fehler'); const d = j.choices?.[0]?.delta || {}; text += d.content || ''; if (d.reasoning || d.reasoning_content) think++; } catch {} };
  await save(false);
  try {
    for (;;) {
      const { value, done } = await rd.read(); if (done) break;
      buf += dec.decode(value, { stream: true }); const q = buf.split('\n'); buf = q.pop(); q.forEach(line);
      if (Date.now() - last > 900) { last = Date.now(); await save(false); }
    }
    line(buf);
  } catch (e) { err = err || 'abgebrochen'; }
  if (job.dead) return;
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
