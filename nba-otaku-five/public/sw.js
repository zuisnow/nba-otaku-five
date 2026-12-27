// NBA OTAKU FIVE service worker
// 本体と選手データは「ネット優先、だめならキャッシュ」。電波がなくても遊べて、つながれば常に最新になる。
const VERSION = 'otaku5-202612280215';
const CORE = ['./', 'players.json', 'study.json', 'attr.json', 'manifest.webmanifest',
  'icons/icon-192.png', 'icons/icon-512.png', 'icons/maskable-512.png', 'icons/apple-touch-icon.png'];

self.addEventListener('install', e => {
  e.waitUntil(caches.open(VERSION).then(c => c.addAll(CORE.map(u => new Request(u, {cache: 'reload'})))).then(() => self.skipWaiting()));
});
self.addEventListener('activate', e => {
  e.waitUntil(caches.keys().then(ks => Promise.all(ks.filter(k => k.startsWith('otaku5-') && k !== VERSION).map(k => caches.delete(k))))
    .then(() => self.clients.claim()));
});
self.addEventListener('fetch', e => {
  const r = e.request, u = new URL(r.url), own = u.origin === location.origin;
  if (r.method !== 'GET' || (own && u.pathname.startsWith('/api/'))) return;   // 対戦の通信には触らない
  if (!own && !/^fonts\.(googleapis|gstatic)\.com$/.test(u.hostname)) return;
  if (own && /\/music\//.test(u.pathname)) {   // 曲は一度読んだら端末に残す（中身を変えるときは名前を変える）
    e.respondWith((async () => {
      const c = await caches.open('music-otaku5-1'), hit = await c.match(r.url);
      if (hit) return hit;
      const res = await fetch(r); if (res.status === 200) await c.put(r.url, res.clone()); return res;
    })());
    return;
  }
  const fresh = own && (r.mode === 'navigate' || /\/(players|study|attr)\.json$/.test(u.pathname));
  const key = own && r.mode === 'navigate' ? new URL('./', self.registration.scope).href : r;   // 招待リンク ?room= 付きでも同じページ
  e.respondWith((async () => {
    const c = await caches.open(VERSION), hit = await c.match(key);
    if (hit && !fresh) return hit;
    const net = fetch(r, fresh ? {cache: 'no-cache'} : undefined).then(async res => {
      if (res.ok || res.type === 'opaque') await c.put(key, res.clone());
      return res;
    });
    if (!hit) return net;
    net.catch(() => {});
    return Promise.race([net.catch(() => hit), new Promise(ok => setTimeout(ok, 4000, hit))]);
  })());
});
