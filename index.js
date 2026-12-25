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
  async fetch(req, env) {
    const url = new URL(req.url);
    if (!url.pathname.startsWith("/api/")) return env.ASSETS.fetch(req);
    if (url.pathname === "/api/health") return json({ ok: true, app: "otaku5" });
    if (!sameOrigin(req, url)) return json({ error: "forbidden" }, 403);

    if (url.pathname === "/api/rooms" && req.method === "POST") {
      for (let i = 0; i < 5; i++) {
        const code = newCode();
        if (await env.ROOMS.getByName(code).create()) return json({ code });
      }
      return json({ error: "busy" }, 503);
    }
    const m = url.pathname.match(/^\/api\/rooms\/([^/]+)\/ws$/);
    if (m && CODE.test(m[1]) && req.headers.get("Upgrade") === "websocket") return env.ROOMS.getByName(m[1]).fetch(req);
    return json({ error: "not found" }, 404);
  },
};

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
