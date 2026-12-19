"""K$ agents: AI helpers that can talk and use your K$ functions as tools.

Real mode uses Claude through the official `anthropic` Python SDK
(pip install anthropic) and your ANTHROPIC_API_KEY.
Demo mode (no key, or demo(true)) answers locally for free.
"""

import os
import re

from . import config
from .errors import KError

DEFAULT_MODEL = "claude-sonnet-5-5"
# Models that accept the server-side refusal fallback.
FALLBACK_MODELS = {"claude-sonnet-5-5", "claude-opus-5", "claude-fable-5-1", "claude-fable-5-2"}
MAX_STEPS = 10

# Parameter names for built-ins that can be handed to an agent as tools.
BUILTIN_PARAMS = {
    "image": ["prompt"],
    "video": ["prompt"],
    "read": ["path"],
    "write": ["path", "text"],
    "caption": ["image", "text"],
    "now": [],
    "random": ["min", "max"],
}


def _sdk():
    try:
        import anthropic
        return anthropic
    except ImportError:
        return None


def real_mode():
    if config.demo_forced():
        return False
    if _sdk() is None:
        return False
    return bool(config.key("ANTHROPIC_API_KEY") or config.key("ANTHROPIC_AUTH_TOKEN")
                or os.path.isdir(os.path.expanduser("~/.config/anthropic")))


class Agent:
    k_type = "agent"

    def __init__(self, interp, name, role, tools, model):
        self.interp = interp
        self.name = name
        self.role = role
        self.model = model or os.environ.get("KD_AGENT_MODEL") or DEFAULT_MODEL
        self.history = []
        self.tools = {}  # api_name -> (callable, [param names], [required])
        for i, f in enumerate(tools or []):
            self._add_tool(f, i)

    def _add_tool(self, f, i):
        from .interp import KFunction, Builtin
        if isinstance(f, KFunction):
            params = [p for p, _ in f.params]
            required = [p for p, d in f.params if d is None]
            doc = f.doc or f"K$ function {f.name}({', '.join(params)})"
        elif isinstance(f, Builtin):
            params = BUILTIN_PARAMS.get(f.name, ["input"])
            required = list(params) if f.name != "random" else []
            doc = f.doc or f.name
        else:
            raise KError("tools=[...] must be a list of functions")
        api_name = re.sub(r"[^A-Za-z0-9_-]", "_", f.name)[:60].strip("_") or f"tool_{i}"
        if api_name in self.tools:
            api_name = f"{api_name}_{i}"
        self.tools[api_name] = (f, params, required, doc)

    def __str__(self):
        return f"<agent {self.name}>"

    # ---- members usable from K$: bot.ask("..."), bot.reset(), bot.name ----
    def k_member(self, interp, name):
        from .interp import Builtin
        if name == "ask":
            return Builtin("ask", lambda a, k, l: self.ask(a[0] if a else ""), "agent.ask(message)")
        if name == "reset":
            return Builtin("reset", lambda a, k, l: self.history.clear(), "agent.reset() - forget the chat")
        if name == "name":
            return self.name
        if name == "role":
            return self.role
        if name == "model":
            return self.model
        if name == "tools":
            return list(self.tools.keys())
        if name == "turns":
            return len([m for m in self.history if m["role"] == "user" and isinstance(m["content"], str)])
        return None

    # ---- the agent loop ----
    def ask(self, message):
        from .interp import display
        message = display(message)
        if not real_mode():
            return self._demo(message)
        return self._claude(message)

    def _run_tool(self, api_name, tool_input):
        f, params, _, _ = self.tools[api_name]
        args = [tool_input.get(p) for p in params if p in tool_input]
        return self.interp.call(f, args, {}, None)

    def _claude(self, message):
        from .interp import display
        anthropic = _sdk()
        client = anthropic.Anthropic()
        self.history.append({"role": "user", "content": message})
        tool_defs = [
            {
                "name": n,
                "description": doc,
                "input_schema": {
                    "type": "object",
                    "properties": {p: {"type": "string", "description": p} for p in params},
                    "required": required,
                },
            }
            for n, (f, params, required, doc) in self.tools.items()
        ]
        extra = {}
        if self.model in FALLBACK_MODELS:
            extra = {"betas": ["server-side-fallback-2026-07-01"], "fallbacks": "default"}
        for _ in range(MAX_STEPS):
            try:
                kwargs = dict(model=self.model, max_tokens=16000, system=self.role, messages=self.history, **extra)
                if tool_defs:
                    kwargs["tools"] = tool_defs
                resp = client.beta.messages.create(**kwargs)
            except anthropic.AuthenticationError:
                self.history.pop()
                raise KError("Claude rejected the API key (check ANTHROPIC_API_KEY)")
            except anthropic.NotFoundError:
                self.history.pop()
                raise KError(f"Model '{self.model}' not found (set KD_AGENT_MODEL or model=...)")
            except anthropic.RateLimitError:
                self.history.pop()
                raise KError("Claude is rate limited right now; try again in a minute")
            except anthropic.APIStatusError as e:
                self.history.pop()
                raise KError(f"Claude API error {e.status_code}: {e.message}")
            except anthropic.APIConnectionError:
                self.history.pop()
                raise KError("Network error talking to Claude")

            # keep every block (thinking included) exactly as returned
            self.history.append({"role": "assistant", "content": resp.content})

            if resp.stop_reason == "refusal":
                return "[the agent declined this request]"
            if resp.stop_reason == "pause_turn":
                continue
            uses = [b for b in resp.content if b.type == "tool_use"]
            if resp.stop_reason != "tool_use" or not uses:
                return "\n".join(b.text for b in resp.content if b.type == "text").strip()
            results = []
            for u in uses:
                note = f"  [{self.name} uses {u.name}]"
                tty = getattr(self.interp.out, "isatty", lambda: False)()
                self.interp.write(f"\033[2m{note}\033[0m" if tty else note)
                try:
                    out = self._run_tool(u.name, u.input or {})
                    results.append({"type": "tool_result", "tool_use_id": u.id, "content": display(out)})
                except KError as e:
                    results.append({"type": "tool_result", "tool_use_id": u.id, "content": str(e), "is_error": True})
            self.history.append({"role": "user", "content": results})
        return "[the agent stopped after too many steps]"

    def _demo(self, message):
        """Free local answer so you can build and test without a key."""
        from .interp import display
        self.history.append({"role": "user", "content": message})
        low = message.lower()
        for api_name, (f, params, required, _) in self.tools.items():
            if api_name.lower() in low or getattr(f, "name", "").lower() in low:
                self.interp.write(f"  [{self.name} uses {api_name}]")
                args = [message] * len(required)
                try:
                    out = self.interp.call(f, args, {}, None)
                except KError as e:
                    out = f"(tool error: {e})"
                reply = f"[demo] {self.name}: I used {api_name} and got: {display(out)}"
                break
        else:
            reply = f"[demo {self.name}] {message[:100]}"
        self.history.append({"role": "assistant", "content": reply})
        return reply


def builtins(interp):
    from .interp import display

    def b_agent(args, kw, line):
        name = display(args[0]) if args else kw.get("name", "agent")
        role = display(args[1]) if len(args) > 1 else kw.get("role", "You are a helpful assistant. Answer briefly.")
        tools = args[2] if len(args) > 2 else kw.get("tools", [])
        if not isinstance(tools, list):
            tools = [tools]
        return Agent(interp, name, role, tools, kw.get("model"))

    def b_ask(args, kw, line):
        if len(args) < 2 or not isinstance(args[0], Agent):
            raise KError('ask(agent, "message") - make one first with agent("name", "role")')
        return args[0].ask(args[1])

    def b_ai(args, kw, line):
        if not args:
            raise KError('ai("question") needs a question')
        role = kw.get("role", "You are a helpful assistant. Answer briefly.")
        return Agent(interp, "ai", role, kw.get("tools", []), kw.get("model")).ask(args[0])

    def b_chain(args, kw, line):
        agents, task = args[0], args[1]
        result = task
        for a in agents:
            if not isinstance(a, Agent):
                raise KError("chain() needs a list of agents")
            interp.write(f"  → {a.name}")
            result = a.ask(result)
        return result

    return [
        ("agent", b_agent, 'agent(name, role, tools=[fn1, fn2], model=...) - make an AI agent'),
        ("ask", b_ask, 'ask(agent, message) - same as agent.ask(message); the agent remembers the chat'),
        ("ai", b_ai, 'ai("question") - one quick answer, no memory'),
        ("chain", b_chain, 'chain([agent1, agent2], task) - each agent works on the previous one\'s answer'),
    ]
