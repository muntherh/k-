"""Keys, demo mode and output folder for K$."""

import os

_state = {"demo": None, "env_loaded": False}


def load_dotenv(folder=None):
    """Read KEY=value lines from a .env file (cwd first). Existing env vars win."""
    for base in [folder, os.getcwd()]:
        if not base:
            continue
        path = os.path.join(base, ".env")
        if os.path.exists(path):
            with open(path, encoding="utf-8") as f:
                for raw in f:
                    line = raw.strip()
                    if not line or line.startswith("#") or "=" not in line:
                        continue
                    k, v = line.split("=", 1)
                    k = k.strip().removeprefix("export ").strip()
                    v = v.strip().strip('"').strip("'")
                    if k and v and k not in os.environ:
                        os.environ[k] = v
    _state["env_loaded"] = True


def key(name):
    v = os.environ.get(name, "").strip()
    return v or None


def demo_forced():
    if _state["demo"] is not None:
        return _state["demo"]
    return os.environ.get("KD_DEMO", "").lower() in ("1", "true", "yes", "on")


def set_demo(on):
    _state["demo"] = bool(on)


def out_dir():
    d = os.environ.get("KD_OUT") or "kd_output"
    os.makedirs(d, exist_ok=True)
    return d


KEYS = [
    ("OPENAI_API_KEY", "images (OpenAI)"),
    ("REPLICATE_API_TOKEN", "images + videos (Replicate)"),
    ("ANTHROPIC_API_KEY", "agents (Claude)"),
]
