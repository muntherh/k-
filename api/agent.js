// One step of a K$ agent. The browser runs the tool loop, because the tools are K$ functions
// that live in the page; this function only talks to Claude with the site owner's key.
import Anthropic from "@anthropic-ai/sdk";
import { guard, body } from "./_lib.js";

let client = null; // made on first use, so the site still loads without a key
const MODEL = process.env.KD_AGENT_MODEL || "claude-sonnet-5-5";
const FALLBACK = new Set(["claude-sonnet-5-5", "claude-opus-5", "claude-fable-5-1", "claude-fable-5-2"]);

export default async function handler(req, res) {
  if (req.method !== "POST") return res.status(405).json({ error: "POST only" });
  if (!guard(req, res, "ANTHROPIC_API_KEY")) return;
  const b = body(req);
  if (!Array.isArray(b.messages) || !b.messages.length || b.messages.length > 60) {
    return res.status(400).json({ error: "messages must be a list of 1 to 60 turns" });
  }
  const tools = Array.isArray(b.tools) ? b.tools.slice(0, 20) : [];
  try {
    const params = {
      model: MODEL, // the site owner picks the model, not the visitor
      max_tokens: 16000,
      system: String(b.system || "You are a helpful assistant.").slice(0, 4000),
      messages: b.messages,
      ...(tools.length ? { tools } : {}),
      ...(FALLBACK.has(MODEL) ? { betas: ["server-side-fallback-2026-07-01"], fallbacks: "default" } : {}),
    };
    client ??= new Anthropic();
    const r = await client.beta.messages.create(params);
    res.status(200).json({ content: r.content, stop_reason: r.stop_reason });
  } catch (e) {
    if (e instanceof Anthropic.AuthenticationError) return res.status(500).json({ error: "Claude rejected the site's API key" });
    if (e instanceof Anthropic.RateLimitError) return res.status(429).json({ error: "Claude is busy, try again in a minute" });
    if (e instanceof Anthropic.APIError) return res.status(500).json({ error: `Claude error ${e.status}: ${e.message}` });
    res.status(500).json({ error: String(e.message || e) });
  }
}
