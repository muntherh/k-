import { guard, body, cleanPrompt, replicateCreate } from "./_lib.js";

export default async function handler(req, res) {
  if (req.method !== "POST") return res.status(405).json({ error: "POST only" });
  if (!guard(req, res, "REPLICATE_API_TOKEN")) return;
  try {
    const b = body(req);
    const input = { prompt: cleanPrompt(b.prompt) };
    if (typeof b.image === "string" && /^(https:|data:image\/)/.test(b.image)) input.first_frame_image = b.image;
    const p = await replicateCreate(process.env.KD_VIDEO_MODEL || "minimax/video-01", input);
    res.status(200).json({ id: p.id });
  } catch (e) {
    res.status(500).json({ error: String(e.message || e) });
  }
}
