// NBA OTAKU FIVE 対戦サーバー（Cloudflare Workers + Durable Objects）
// 1部屋 = Room 1つ。サーバーは「開始の内容」と「指名の記録」を順番どおりに持つだけで、
// 画面の計算は両方のスマホが同じ記録から行う。切断・再読み込みしても記録から復元できる。
import { DurableObject } from "cloudflare:workers";

const ABC = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"; // 見間違えやすい I O 0 1 を除く
const CODE = /^[A-HJ-NP-Z2-9]{5}$/;
const DAY = 24 * 60 * 60 * 1000;
const json = (o, status = 200) => new Response(JSON.stringify(o), { status, headers: { "content-type": "application/json", "cache-control": "no-store" } });
const newCode = () => [...crypto.getRandomValues(new Uint8Array(5))].map(b => ABC[b % 32]).join("");
const sameOrigin = (req, url) => { const o = req.headers.get("Origin"); try { return !!o && new URL(o).host === url.host; } catch { return false; } };

export default {
  async fetch(req, env, ctx) {
    const url = new URL(req.url);
    if (!url.pathname.startsWith("/api/")) return env.ASSETS.fetch(req);
    if (url.pathname === "/api/health") return json({ ok: true, app: "otaku5" });
    if (url.pathname.startsWith("/api/music") && req.method === "GET") return musicGet(req, url, env, ctx);
    if (!sameOrigin(req, url)) return json({ error: "forbidden" }, 403);
    if (url.pathname.startsWith("/api/music")) return musicPut(req, url, env);

    if (url.pathname === "/api/rooms" && req.method === "POST") {
      for (let i = 0; i < 5; i++) {
        const code = newCode();
        if (await env.ROOMS.getByName(code).create()) return json({ code });
      }
      return json({ error: "busy" }, 503);
    }
    if (url.pathname === "/api/save" && req.method === "POST") return vault(req, env);
    const m = url.pathname.match(/^\/api\/rooms\/([^/]+)\/ws$/);
    if (m && CODE.test(m[1]) && req.headers.get("Upgrade") === "websocket") return env.ROOMS.getByName(m[1]).fetch(req);
    return json({ error: "not found" }, 404);
  },
};

/* ---------- カードと記録の自動保存 ----------
   引き継ぎコード（16文字）を知っている人だけが読み書きできる。名前やメールは受け取らない */
const SAVE = /^[A-HJ-NP-Z2-9]{16}$/, SAVE_MAX = 700000;
async function vault(req, env) {
  const raw = await req.text();
  if (raw.length > SAVE_MAX) return json({ error: "too large" }, 413);
  let m; try { m = JSON.parse(raw); } catch { return json({ error: "bad" }, 400); }
  if (!m || !SAVE.test(m.code)) return json({ error: "bad code" }, 400);
  const v = env.VAULTS.getByName(m.code);
  if (m.op === "get") { const r = await v.read(); return r ? json(r) : json({ error: "not found" }, 404); }
  if (m.op === "del") { await v.wipe(); return json({ ok: true }); }
  if (m.op === "put") {
    const d = m.d, ks = d && typeof d === "object" && !Array.isArray(d) ? Object.keys(d) : [];
    if (!ks.length || ks.length > 40 || !ks.every(k => /^otaku5[a-z0-9]{1,20}$/.test(k) && typeof d[k] === "string")) return json({ error: "bad data" }, 400);
    const r = await v.write(d, m.rev | 0, String(m.dev || "").slice(0, 40), !!m.force);
    return json(r, r.conflict ? 409 : 200);
  }
  return json({ error: "bad op" }, 400);
}

/* ---------- みんなに配る曲 ----------
   聴くのは誰でも。足す・消す・並べるのは管理者の合言葉を知っている人だけ（ここにあるのは合言葉のハッシュ） */
const ADMIN = "c9ceaf299ede0a4b1ffe7a3449504a87fee3ab70350cf3463fbc5072e8d6c8b5";
const SONG = /^[a-z0-9]{12}$/, SONG_MAX = 40 * 1024 * 1024, SONGS = 60, PART = 1024 * 1024;
const TYPES = ["audio/mpeg", "audio/wav"];
const list = env => env.MUSIC.getByName("list"), song = (env, id) => env.MUSIC.getByName("song-" + id);
async function musicGet(req, url, env, ctx) {
  if (url.pathname === "/api/music") return json(await list(env).all());
  const id = url.pathname.slice(11);
  if (!SONG.test(id)) return json({ error: "not found" }, 404);
  const key = new Request(url.origin + "/api/music/" + id), hit = await caches.default.match(key);
  if (hit) return hit;
  const s = song(env, id), m = await s.meta();
  if (!m) return json({ error: "not found" }, 404);
  let i = 0;
  const body = new ReadableStream({ async pull(c) { if (i >= m.parts) return c.close(); c.enqueue(new Uint8Array(await s.part(i++))); } });
  const res = new Response(body.pipeThrough(new FixedLengthStream(m.size)), { headers: { "content-type": m.type, "cache-control": "public, max-age=31536000, immutable", "x-content-type-options": "nosniff" } });
  ctx.waitUntil(caches.default.put(key, res.clone()).catch(() => {}));
  return res;
}
async function musicPut(req, url, env) {
  const h = new Uint8Array(await crypto.subtle.digest("SHA-256", new TextEncoder().encode((req.headers.get("x-key") || "").slice(0, 64))));
  if ([...h].map(b => b.toString(16).padStart(2, "0")).join("") !== ADMIN) return json({ error: "forbidden" }, 403);
  const path = url.pathname.slice(10), L = list(env);
  if (path === "/check" && req.method === "POST") return json({ ok: true });
  if (path === "/order" && req.method === "PUT") {
    let o; try { o = await req.json(); } catch { return json({ error: "bad" }, 400); }
    if (!Array.isArray(o) || o.length > 200 || !o.every(k => typeof k === "string" && /^[a-z0-9:]{1,20}$/.test(k))) return json({ error: "bad" }, 400);
    await L.order(o); return json({ ok: true });
  }
  if (path === "" && req.method === "POST") {
    const type = req.headers.get("content-type"), name = [...(url.searchParams.get("n") || "").replace(/[\u0000-\u001f]/g, "").trim()].slice(0, 60).join("") || "曲";
    if (!TYPES.includes(type) || !req.body) return json({ error: "bad type" }, 400);
    if ((await L.all()).l.length >= SONGS) return json({ error: "full" }, 409);
    const id = [...crypto.getRandomValues(new Uint8Array(12))].map(b => "abcdefghijklmnopqrstuvwxyz012345"[b % 32]).join(""), s = song(env, id);
    let size = 0, parts = 0, buf = new Uint8Array(PART), n = 0;
    try {
      for await (let c of req.body) {
        size += c.length; if (size > SONG_MAX) throw 413;
        while (c.length) { const k = Math.min(PART - n, c.length); buf.set(c.subarray(0, k), n); n += k; c = c.subarray(k); if (n === PART) { await s.put(parts++, buf.slice()); n = 0; } }
      }
      if (n) await s.put(parts++, buf.slice(0, n));
      if (size < 1000) throw 400;
      await s.done({ size, parts, type });
      if (!await L.add({ id, n: name, size })) throw 409;
    } catch (e) { await s.wipe(); return json({ error: "failed" }, typeof e === "number" ? e : 500); }
    return json({ id, n: name });
  }
  if (req.method === "DELETE" && SONG.test(path.slice(1))) {
    const id = path.slice(1); await L.drop(id); await song(env, id).wipe();
    await caches.default.delete(new Request(url.origin + "/api/music/" + id)); return json({ ok: true });
  }
  return json({ error: "not found" }, 404);
}

const validStart = s => s && s.v === 3 && typeof s === "object" && (s.type === "golf" || s.type === "draft")
  && Array.isArray(s.seq) && s.seq.length === 10 && s.seq.every(x => x === 0 || x === 1);

export class Room extends DurableObject {
  constructor(ctx, env) {
    super(ctx, env);
    ctx.setWebSocketAutoResponse(new WebSocketRequestResponsePair("ping", "pong"));
  }
  async load() { return (this.room ??= await this.ctx.storage.get("room")); }
  async save() { await this.ctx.storage.put("room", this.room); }

  async create() {
    if (await this.load()) return false;
    this.room = { ver: "", seats: [null, null], gid: 0, start: null, picks: [] };
    await this.save();
    await this.ctx.storage.setAlarm(Date.now() + DAY);
    return true;
  }
  async alarm() { await this.destroy("expired"); }
  async destroy(why) {
    for (const ws of this.ctx.getWebSockets()) { try { ws.close(4404, why); } catch {} }
    this.room = undefined;
    await this.ctx.storage.deleteAlarm();
    await this.ctx.storage.deleteAll();
  }

  sockets(seat, except) {
    return this.ctx.getWebSockets().filter(ws => ws !== except && ws.readyState === 1 && ws.deserializeAttachment()?.seat === seat);
  }
  cast(o) { const s = JSON.stringify(o); for (const seat of [0, 1]) for (const ws of this.sockets(seat)) { try { ws.send(s); } catch {} } }
  // cid（端末ごとの合言葉）は相手に送らない
  seatInfo(gone) { return this.room.seats.map((s, i) => s && { name: s.name, on: this.sockets(i, gone).length > 0 }); }
  sync(ws, seat) { ws.send(JSON.stringify({ t: "sync", seat, seats: this.seatInfo(), gid: this.room.gid, start: this.room.start, picks: this.room.picks })); }

  async fetch(req) {
    const q = new URL(req.url).searchParams;
    const cid = String(q.get("cid") || "").slice(0, 64), ver = String(q.get("v") || "").slice(0, 40);
    const name = [...String(q.get("name") || "").trim()].slice(0, 10).join("");
    const [client, server] = Object.values(new WebSocketPair());
    const refuse = (code, why) => { server.accept(); server.close(code, why); return new Response(null, { status: 101, webSocket: client }); };

    const room = await this.load();
    if (!room) return refuse(4404, "no room");
    if (cid.length < 16) return refuse(4400, "bad id");
    let seat = room.seats.findIndex(s => s && s.cid === cid);
    if (seat < 0) {
      seat = room.seats.findIndex(s => !s);
      if (seat < 0) return refuse(4403, "full");
      if (seat === 1 && ver !== room.ver) return refuse(4409, "version");
    }
    if (seat === 0) room.ver = ver;
    room.seats[seat] = { cid, name: name || (seat ? "ゲスト" : "ホスト") };
    await this.save();
    await this.ctx.storage.setAlarm(Date.now() + DAY);

    for (const old of this.sockets(seat)) { try { old.close(4000, "replaced"); } catch {} }
    this.ctx.acceptWebSocket(server);
    server.serializeAttachment({ seat });
    this.sync(server, seat);
    this.cast({ t: "seats", seats: this.seatInfo() });
    return new Response(null, { status: 101, webSocket: client });
  }

  async webSocketMessage(ws, raw) {
    if (typeof raw !== "string" || raw.length > 8192) return;
    let m; try { m = JSON.parse(raw); } catch { return; }
    const seat = ws.deserializeAttachment()?.seat, room = await this.load();
    if (!room || (seat !== 0 && seat !== 1) || !m) return;

    if (m.t === "start") {                       // 開始・再戦はホストだけ
      if (seat !== 0 || !validStart(m.start) || !this.sockets(1).length) return;
      room.gid++; room.start = m.start; room.picks = [];
      await this.save();
      await this.ctx.storage.setAlarm(Date.now() + DAY);
      this.cast({ t: "start", gid: room.gid, start: room.start });
    } else if (m.t === "pick") {                 // 手番の人の、次の番号の指名だけ受け付ける
      const i = room.picks.length;
      const pid = m.pid === null ? null : String(m.pid || "").slice(0, 20);
      const bad = m.gid !== room.gid || !room.start || i >= 10 || m.i !== i || room.start.seq[i] !== seat
        || !(Number.isInteger(m.pos) && m.pos >= 0 && m.pos < 5)
        || room.picks.some((p, k) => room.start.seq[k] === seat && p.pos === m.pos)   // その枠はもう埋まっている
        || pid === "" || (pid !== null && room.picks.some(p => p.pid === pid));
      if (bad) return this.sync(ws, seat);
      const pick = { pid, pos: m.pos, rand: !!m.rand, f: Math.max(0, Math.min(99, m.f | 0)) };
      room.picks.push(pick);
      await this.save();
      this.cast({ t: "pick", gid: room.gid, i, pick });
    } else if (m.t === "foul") {                 // 相手の画面に出すだけで記録しない
      const s = JSON.stringify({ t: "foul", pid: String(m.pid || "").slice(0, 20) });
      for (const o of this.sockets(1 - seat)) o.send(s);
    } else if (m.t === "leave") {
      if (seat === 0) return this.destroy("host left");
      room.seats[1] = null; room.start = null; room.picks = [];
      await this.save();
      ws.serializeAttachment({ seat: -1 });
      ws.close(1000, "bye");
      this.cast({ t: "left", seats: this.seatInfo() });
    }
  }
  async gone(ws) { if (await this.load()) this.cast({ t: "seats", seats: this.seatInfo(ws) }); }
  async webSocketClose(ws, code) { try { ws.close(code === 1005 || code === 1006 ? 1000 : code); } catch {} await this.gone(ws); }
  async webSocketError(ws) { await this.gone(ws); }
}

/* 1つのコード = Vault 1つ。最後の保存から400日で消える */
export class Vault extends DurableObject {
  async read() { const v = await this.ctx.storage.get("v"); return v ? { rev: v.rev, at: v.at, d: v.d } : null; }
  async write(d, rev, dev, force) {
    const c = await this.ctx.storage.get("v");
    // ほかの端末が先に保存していたら上書きしない
    if (c && c.rev !== rev && c.dev !== dev && !force) return { conflict: true, rev: c.rev, at: c.at };
    const v = { rev: (c ? c.rev : 0) + 1, at: Date.now(), dev, d };
    await this.ctx.storage.put("v", v);
    await this.ctx.storage.setAlarm(Date.now() + 400 * DAY);
    return { rev: v.rev, at: v.at };
  }
  async wipe() { await this.ctx.storage.deleteAlarm(); await this.ctx.storage.deleteAll(); }
  async alarm() { await this.wipe(); }
}

/* "list"＝曲名と並び順、"song-…"＝1曲ぶんの中身（1MBずつ） */
export class Music extends DurableObject {
  async all() { return (await this.ctx.storage.get("all")) || { l: [], od: [] }; }
  async add(x) { const a = await this.all(); if (a.l.length >= SONGS) return false; a.l.push(x); await this.ctx.storage.put("all", a); return true; }
  async drop(id) { const a = await this.all(); a.l = a.l.filter(x => x.id !== id); a.od = a.od.filter(k => k !== "s:" + id); await this.ctx.storage.put("all", a); }
  async order(od) { const a = await this.all(); a.od = od; await this.ctx.storage.put("all", a); }
  async put(i, b) { await this.ctx.storage.put("p" + i, b); }
  async done(m) { await this.ctx.storage.put("m", m); }
  async meta() { return (await this.ctx.storage.get("m")) || null; }
  async part(i) { return this.ctx.storage.get("p" + i); }
  async wipe() { await this.ctx.storage.deleteAll(); }
}
