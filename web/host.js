// Where K$ media and agents actually run.
//   demo     : free, in the browser (canvas pictures, animated videos, echo agents)
//   claude   : inside a Claude artifact, agents use the viewer's own Claude (sample capability)
//   server   : on Vercel, /api/* calls OpenAI, Replicate and Claude with the owner's keys
import { Media, KError, display } from "./kdollar.js";

const SIZES = { square: [1024, 1024], wide: [1536, 1024], tall: [1024, 1536] };
const VIDEO = { wide: [1280, 720], tall: [720, 1280], square: [1024, 1024] };

function hash(str) {
  let h = 2166136261;
  for (const c of str) h = Math.imul(h ^ c.codePointAt(0), 16777619);
  return h >>> 0;
}
function colors(prompt) {
  const h = hash(prompt);
  const a = h % 360, b = (a + 40 + ((h >> 9) % 120)) % 360;
  return [`hsl(${a} 70% 52%)`, `hsl(${b} 65% 32%)`];
}
function wrap(ctx, text, max) {
  const words = text.split(/\s+/), lines = []; let cur = "";
  for (const w of words) {
    const t = cur ? cur + " " + w : w;
    if (ctx.measureText(t).width > max && cur) { lines.push(cur); cur = w; } else cur = t;
  }
  if (cur) lines.push(cur);
  return lines;
}

export function demoPicture(prompt, w, h, label = "K$ DEMO") {
  const c = document.createElement("canvas"); c.width = w; c.height = h;
  const x = c.getContext("2d");
  const [c1, c2] = colors(prompt);
  const g = x.createLinearGradient(0, 0, w * 0.4, h); g.addColorStop(0, c1); g.addColorStop(1, c2);
  x.fillStyle = g; x.fillRect(0, 0, w, h);
  // a few soft shapes so each picture looks different
  let s = hash(prompt + "shapes");
  for (let i = 0; i < 7; i++) {
    s = Math.imul(s ^ (s >>> 13), 1274126177) >>> 0;
    x.globalAlpha = 0.12; x.fillStyle = i % 2 ? "#fff" : "#000";
    x.beginPath(); x.arc((s % w), ((s >> 8) % h), w * (0.08 + (s % 17) / 60), 0, Math.PI * 2); x.fill();
  }
  x.globalAlpha = 1;
  const pad = w * 0.07;
  x.fillStyle = "rgba(0,0,0,.72)";
  x.beginPath(); x.roundRect(pad, h * 0.34, w - pad * 2, h * 0.36, w * 0.03); x.fill();
  x.textAlign = "center"; x.textBaseline = "middle";
  x.fillStyle = "#ffc400"; x.font = `800 ${Math.round(w / 11)}px Figtree, system-ui, sans-serif`;
  x.fillText("K$", w / 2, h * 0.44);
  x.fillStyle = "#fff"; x.font = `600 ${Math.round(w / 34)}px Figtree, system-ui, sans-serif`;
  wrap(x, prompt, w - pad * 3).slice(0, 3).forEach((l, i) => x.fillText(l, w / 2, h * 0.54 + i * (w / 26)));
  x.font = `600 ${Math.round(w / 48)}px Figtree, system-ui, sans-serif`; x.fillStyle = "rgba(255,255,255,.85)";
  x.fillText(label, w / 2, h * 0.92);
  return c.toDataURL("image/png");
}

function loadImage(src) {
  return new Promise((res, rej) => { const i = new Image(); i.crossOrigin = "anonymous"; i.onload = () => res(i); i.onerror = () => rej(new KError("Couldn't load that picture")); i.src = src; });
}

async function captionPicture(src, text) {
  const img = await loadImage(src);
  const c = document.createElement("canvas"); c.width = img.naturalWidth; c.height = img.naturalHeight;
  const x = c.getContext("2d"); const w = c.width, h = c.height;
  x.drawImage(img, 0, 0);
  x.fillStyle = "#000"; x.fillRect(0, h * 0.84, w, h * 0.16);
  x.fillStyle = "#fff"; x.textAlign = "center"; x.textBaseline = "middle";
  x.font = `800 ${Math.round(w / 20)}px Figtree, system-ui, sans-serif`;
  x.fillText(text, w / 2, h * 0.92, w * 0.92);
  try { return c.toDataURL("image/png"); } catch { throw new KError("This picture can't be edited in the browser"); }
}

export function createHost(ui) {
  const state = { demo: false, server: null, sample: null, code: null };
  try { state.code = sessionStorage.getItem("kd-code"); } catch {}

  async function api(path, body) {
    const opts = { headers: { "content-type": "application/json" } };
    if (state.code) opts.headers["x-kd-code"] = state.code;
    if (body !== undefined) { opts.method = "POST"; opts.body = JSON.stringify(body); }
    const r = await fetch(path, opts);
    const j = await r.json().catch(() => ({}));
    if (!r.ok) throw new KError(j.error || `Server error ${r.status}`);
    return j;
  }
  async function poll(id, what) {
    const t0 = Date.now();
    for (;;) {
      await new Promise((r) => setTimeout(r, 3000));
      const p = await api(`/api/replicate?id=${encodeURIComponent(id)}`);
      if (p.status === "succeeded") return p.output;
      if (p.status === "failed" || p.status === "canceled") throw new KError(`The ${what} ${p.status}: ${p.error || ""}`);
      const secs = Math.round((Date.now() - t0) / 1000);
      if (secs % 15 < 3) ui.note(`still making your ${what} (${secs}s)…`);
      if (secs > 900) throw new KError(`The ${what} took more than 15 minutes`);
    }
  }
  const can = (what) => !state.demo && state.server && state.server[what] && !state.server.locked;

  const host = {
    files: new Map(),
    print: (t) => ui.print(t),
    echo: (t) => ui.echo(t),
    showMedia: (m) => ui.media(m),
    input: (q) => ui.input(q),
    setDemo(on) { state.demo = !!on; },
    forced() { return state.demo; },
    isDemo() { return state.demo || !(can("image") || can("video") || can("agent") || state.sample); },

    async detect() {
      try {
        const r = await fetch("/api/status", { headers: state.code ? { "x-kd-code": state.code } : {} });
        if (r.ok) state.server = await r.json();
      } catch {}
      return state.server;
    },
    attachSample(sample) { state.sample = sample; },
    async unlock(code) {
      state.code = code;
      try { sessionStorage.setItem("kd-code", code); } catch {}
      await host.detect();
      return state.server && !state.server.locked;
    },
    statusLines() {
      const s = state.server;
      const yes = (b) => (b ? "✔" : "✘");
      const lines = [];
      if (state.demo) lines.push("demo mode is forced on (demo(false) to switch it off)");
      lines.push(`${yes(can("image"))} images  ${can("image") ? "real (" + s.image + ")" : "demo pictures"}`);
      lines.push(`${yes(can("video"))} videos  ${can("video") ? "real (" + s.video + ")" : "demo animations"}`);
      const ag = can("agent") ? "real (Claude via this site)" : !state.demo && state.sample ? "real (your own Claude, inside Claude)" : "demo answers";
      lines.push(`${yes(ag.startsWith("real"))} agents  ${ag}`);
      if (s && s.locked) lines.push("this site has keys but is locked: type :unlock CODE");
      return lines;
    },

    async image(prompt, { size }) {
      const [w, h] = SIZES[size] || SIZES.square;
      if (can("image")) {
        ui.note("drawing…");
        const r = await api("/api/image", { prompt, size: `${w}x${h}` });
        const src = r.src || (await poll(r.id, "picture"));
        return new Media("image", prompt, Array.isArray(src) ? src[0] : src);
      }
      return new Media("image", prompt, demoPicture(prompt, w / 2, h / 2, "K$ DEMO PICTURE"));
    },

    async video(prompt, { seconds, size, image }) {
      if (can("video")) {
        ui.note("starting your video, this can take a few minutes…");
        const r = await api("/api/video", { prompt, image: image ? image.src : null });
        const out = await poll(r.id, "video");
        return new Media("video", prompt, Array.isArray(out) ? out[0] : out);
      }
      const [w, h] = VIDEO[size] || VIDEO.wide;
      const frame = image ? image.src : demoPicture(prompt, w, h, "K$ DEMO VIDEO");
      return new Media("video", prompt, null, { frames: [frame], seconds: Number(seconds) || 5, size });
    },

    async caption(pic, text) {
      return new Media("image", `${pic.prompt} + "${text}"`, await captionPicture(pic.src, text));
    },

    async agentAsk(agent, message) {
      if (can("agent")) return serverAgent(agent, message);
      if (!state.demo && state.sample) return sampleAgent(agent, message);
      agent.history.push({ role: "user", content: message });
      const reply = await agent.demoAnswer(message);
      agent.history.push({ role: "assistant", content: reply });
      return reply;
    },
  };

  // Claude inside an artifact: memoryless, so the whole text history is sent each time.
  async function sampleAgent(agent, message) {
    const msgs = [...agent.history.filter((m) => typeof m.content === "string"), { role: "user", content: message }];
    const input = [{ role: "user", content: `${agent.role}\n\n---\n\n${msgs[0].content}` }, ...msgs.slice(1)];
    const tools = agent.toolSpecs().map((t) => ({
      name: t.name, description: t.description, inputSchema: t.input_schema,
      execute: (inp) => agent.runTool(t.name, inp),
    }));
    let res;
    try { res = await state.sample(input, { tools: tools.length ? tools : undefined, cache: false, modelTier: "default" }); }
    catch (e) {
      if (e && e.code === "not_granted") { state.sample = null; return agent.ask(message); }
      throw new KError(e && e.code === "rate_limited" ? "Claude is busy, try again in a minute" : `Claude: ${(e && e.message) || e}`);
    }
    agent.history.push({ role: "user", content: message }, { role: "assistant", content: res.text });
    return res.text;
  }

  // Claude through the site's own /api/agent: the browser runs the tool loop, so tools can be K$ functions.
  async function serverAgent(agent, message) {
    agent.history.push({ role: "user", content: message });
    for (let step = 0; step < 10; step++) {
      let r;
      try { r = await api("/api/agent", { system: agent.role, messages: agent.history, tools: agent.toolSpecs(), model: agent.model }); }
      catch (e) { agent.history.pop(); throw e; }
      agent.history.push({ role: "assistant", content: r.content });
      if (r.stop_reason === "refusal") return "[the agent declined this request]";
      if (r.stop_reason === "pause_turn") continue;
      const uses = r.content.filter((b) => b.type === "tool_use");
      if (r.stop_reason !== "tool_use" || !uses.length) return r.content.filter((b) => b.type === "text").map((b) => b.text).join("\n").trim();
      const results = [];
      for (const u of uses) {
        try { results.push({ type: "tool_result", tool_use_id: u.id, content: await agent.runTool(u.name, u.input || {}) }); }
        catch (e) { results.push({ type: "tool_result", tool_use_id: u.id, content: String(e), is_error: true }); }
      }
      agent.history.push({ role: "user", content: results });
    }
    return "[the agent stopped after too many steps]";
  }

  return host;
}
