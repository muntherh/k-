// Shared helpers for the K$ web API (Vercel functions). Files starting with _ are not routes.

export function access(req) {
  // Real calls spend the site owner's money, so they need the access code unless KD_PUBLIC=1.
  if (process.env.KD_PUBLIC === "1") return true;
  const code = process.env.KD_ACCESS_CODE;
  return Boolean(code) && req.headers["x-kd-code"] === code;
}

export function guard(req, res, needKey) {
  if (!process.env[needKey]) { res.status(503).json({ error: "This service isn't set up on this site" }); return false; }
  if (!access(req)) { res.status(401).json({ error: "Locked: type :unlock CODE in the terminal" }); return false; }
  return true;
}

export function body(req) {
  if (req.body && typeof req.body === "object") return req.body;
  try { return JSON.parse(req.body || "{}"); } catch { return {}; }
}

export function cleanPrompt(p) {
  const s = String(p ?? "").trim();
  if (!s) throw new Error("Empty prompt");
  return s.slice(0, 2000);
}

export async function replicateCreate(model, input, wait = 0) {
  const headers = { Authorization: `Bearer ${process.env.REPLICATE_API_TOKEN}`, "Content-Type": "application/json" };
  if (wait) headers.Prefer = `wait=${wait}`;
  const r = await fetch(`https://api.replicate.com/v1/models/${model}/predictions`, { method: "POST", headers, body: JSON.stringify({ input }) });
  const j = await r.json();
  if (!r.ok) throw new Error(j.detail || j.title || `Replicate error ${r.status}`);
  return j;
}
