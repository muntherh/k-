"""The K$ terminal."""

import os
import sys

from . import __version__, config
from .errors import KError
from .interp import Interpreter, show, KFunction, Builtin
from .lexer import open_brackets

USE_COLOR = sys.stdout.isatty() and not os.environ.get("NO_COLOR")
if os.name == "nt":
    os.system("")  # turns on colors in the Windows terminal


def c(code, text):
    return f"\033[{code}m{text}\033[0m" if USE_COLOR else text


GOLD, DIM, RED, GREEN, CYAN, BOLD = "38;5;220", "2", "38;5;203", "38;5;114", "38;5;81", "1"

BANNER = r"""
  ██╗  ██╗ ▄▄███▄▄·
  ██║ ██╔╝ ██╔════╝
  █████╔╝  ███████╗
  ██╔═██╗  ╚════██║
  ██║  ██╗ ███████║
  ╚═╝  ╚═╝ ╚═▀▀▀══╝
"""

HELP = """
  K$ quick guide
  ──────────────
  let name = "Munther"          make a variable
  say "Hi ${name}"              print (with ${...} inside text)
  fn add(a, b) { a + b }        a function (last line is returned)
  if x > 3 { ... } else { ... } conditions      while / for i in range(5)
  [1, 2, 3]   {"key": "value"}  lists and dicts

  image("a falcon over Muscat")             -> picture file
  video("waves at sunset", seconds=5)       -> video file
  let bot = agent("Sara", "You write short Arabic ads")
  bot.ask("an ad for a coffee shop")       -> answer text
  "a red car" -> image -> view               pipes: pass a value along

  Terminal commands:
    :help   this guide          :keys   which API keys are set
    :vars   your variables      :demo   switch demo mode on/off
    :run f  run a .kd file      :clear  clear the screen
    :quit   leave (or Ctrl+D)
"""


def format_error(e, src=None):
    msg = c(RED, "✘ ") + c(RED, str(e))
    if src and getattr(e, "line", None):
        lines = src.splitlines()
        if 0 < e.line <= len(lines):
            msg += "\n  " + c(DIM, f"{e.line} | ") + lines[e.line - 1].strip()
    return msg


def setup_history():
    try:
        import readline
    except ImportError:
        return None
    path = os.path.join(os.path.expanduser("~"), ".kdollar_history")
    try:
        readline.read_history_file(path)
    except OSError:
        pass
    readline.set_history_length(1000)
    import atexit
    atexit.register(lambda: _save(readline, path))
    return readline


def _save(readline, path):
    try:
        readline.write_history_file(path)
    except OSError:
        pass


def banner():
    print(c(GOLD, BANNER))
    print(c(BOLD, f"  K$ v{__version__}") + c(DIM, "  ·  images · videos · agents · type :help"))
    keys = [k for k, _ in config.KEYS if config.key(k)]
    mode = "real APIs: " + ", ".join(keys) if keys else "demo mode (no API keys yet, everything is free and local)"
    if config.demo_forced():
        mode = "demo mode (forced)"
    print(c(DIM, f"  {mode}\n"))


def repl():
    config.load_dotenv()
    setup_history()
    interp = Interpreter()
    banner()
    buf = []
    while True:
        prompt = c(GOLD, "k$ ") + c(DIM, "› ") if not buf else c(DIM, "  … ")
        try:
            line = input(prompt)
        except EOFError:
            print()
            break
        except KeyboardInterrupt:
            print()
            buf = []
            continue

        if not buf and line.strip().startswith(":"):
            if command(line.strip(), interp) == "quit":
                break
            continue

        buf.append(line)
        src = "\n".join(buf)
        if open_brackets(src) > 0:
            continue
        buf = []
        if not src.strip():
            continue
        try:
            val = interp.run_source(src)
            if val is not None and not isinstance(val, (KFunction, Builtin)):
                print(c(GREEN, show(val)))
        except KError as e:
            print(format_error(e, src))
        except KeyboardInterrupt:
            print(c(RED, "  stopped"))
        except RecursionError:
            print(c(RED, "✘ too much recursion (a function keeps calling itself)"))
    print(c(DIM, "  bye 👋"))


def command(cmd, interp):
    name, _, arg = cmd.partition(" ")
    if name in (":quit", ":q", ":exit"):
        return "quit"
    if name in (":help", ":h"):
        print(c(CYAN, HELP))
    elif name == ":keys":
        interp.call(interp.globals.get("keys"), [], {}, None)
    elif name == ":demo":
        config.set_demo(not config.demo_forced())
        print(c(GOLD, f"  demo mode {'ON' if config.demo_forced() else 'OFF (real APIs where keys exist)'}"))
    elif name == ":vars":
        mine = {k: v for k, v in interp.globals.vars.items() if not isinstance(v, Builtin)}
        if not mine:
            print(c(DIM, "  no variables yet"))
        for k, v in mine.items():
            print(f"  {c(CYAN, k)} = {show(v)}")
    elif name == ":clear":
        os.system("cls" if os.name == "nt" else "clear")
    elif name == ":run":
        try:
            interp.run_file(arg.strip())
        except FileNotFoundError:
            print(c(RED, f"✘ file not found: {arg.strip()}"))
        except KError as e:
            print(format_error(e))
    else:
        print(c(RED, f"  unknown command {name}, try :help"))


def run_file(path):
    config.load_dotenv(os.path.dirname(os.path.abspath(path)))
    interp = Interpreter()
    try:
        with open(path, encoding="utf-8") as f:
            src = f.read()
    except FileNotFoundError:
        print(c(RED, f"✘ file not found: {path}"))
        return 1
    try:
        interp.run_file(path)
        return 0
    except KError as e:
        print(format_error(e, src), file=sys.stderr)
        return 1
    except KeyboardInterrupt:
        return 130
