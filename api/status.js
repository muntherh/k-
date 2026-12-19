import { access } from "./_lib.js";

export default function handler(req, res) {
  const has = (k) => Boolean(process.env[k]);
  res.setHeader("Cache-Control", "no-store");
  res.status(200).json({
    image: has("OPENAI_API_KEY") ? "OpenAI" : has("REPLICATE_API_TOKEN") ? "Replicate" : false,
    video: has("REPLICATE_API_TOKEN") ? "Replicate" : false,
    agent: has("ANTHROPIC_API_KEY") ? "Claude" : false,
    locked: !access(req),
  });
}
