import { guard, body, cleanPrompt, replicateCreate, access } from "./_lib.js";

const SIZES = new Set(["1024x1024", "1536x1024", "1024x1536"]);

export default async function handler(req, res) {
  if (req.method !== "POST") return res.status(405).json({ error: "POST only" });
  const key = process.env.OPENAI_API_KEY ? "OPENAI_API_KEY" : "REPLICATE_API_TOKEN";
  if (!guard(req, res, key)) return;
  try {
    const b = body(req);
    const prompt = cleanPrompt(b.prompt);
    const size = SIZES.has(b.size) ? b.size : "1024x1024";
    if (key === "OPENAI_API_KEY") {
      const r = await fetch("https://api.openai.com/v1/images/generations", {
        method: "POST",
        headers: { Authorization: `Bearer ${process.env.OPENAI_API_KEY}`, "Content-Type": "application/json" },
        body: JSON.stringify({ model: process.env.KD_IMAGE_MODEL || "gpt-image-1", prompt, size, n: 1 }),
      });
      const j = await r.json();
      if (!r.ok) throw new Error(j.error?.message || `OpenAI error ${r.status}`);
      const item = j.data?.[0] || {};
      return res.status(200).json({ src: item.b64_json ? `data:image/png;base64,${item.b64_json}` : item.url });
    }
    const [w, h] = size.split("x").map(Number);
    const ratio = w === h ? "1:1" : w > h ? "3:2" : "2:3";
    const p = await replicateCreate(process.env.KD_IMAGE_MODEL_REPLICATE || "black-forest-labs/flux-schnell",
      { prompt, aspect_ratio: ratio, output_format: "png" }, 50);
    if (p.status === "succeeded") return res.status(200).json({ src: Array.isArray(p.output) ? p.output[0] : p.output });
    if (p.status === "failed" || p.status === "canceled") throw new Error(p.error || "Image failed");
    return res.status(200).json({ id: p.id });
  } catch (e) {
    res.status(500).json({ error: String(e.message || e) });
  }
}
