// Checks on a running Replicate job (pictures and videos take a while).
import { guard } from "./_lib.js";

export default async function handler(req, res) {
  if (!guard(req, res, "REPLICATE_API_TOKEN")) return;
  const id = String(req.query.id || "");
  if (!/^[a-z0-9]+$/i.test(id)) return res.status(400).json({ error: "Bad id" });
  try {
    const r = await fetch(`https://api.replicate.com/v1/predictions/${id}`, {
      headers: { Authorization: `Bearer ${process.env.REPLICATE_API_TOKEN}` },
    });
    const p = await r.json();
    if (!r.ok) throw new Error(p.detail || `Replicate error ${r.status}`);
    res.setHeader("Cache-Control", "no-store");
    res.status(200).json({ status: p.status, output: p.output ?? null, error: p.error ?? null });
  } catch (e) {
    res.status(500).json({ error: String(e.message || e) });
  }
}
