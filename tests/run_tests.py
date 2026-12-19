"""Run: python tests/run_tests.py"""

import io
import os
import sys
import tempfile
import types

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
os.environ["KD_DEMO"] = "1"

from kdollar.interp import Interpreter  # noqa: E402
from kdollar.errors import KError  # noqa: E402

passed = failed = 0


def run(src):
    out = io.StringIO()
    Interpreter(out=out).run_source(src)
    return out.getvalue().strip()


def check(name, src, expected):
    global passed, failed
    try:
        got = run(src)
    except KError as e:
        got = f"ERROR {e}"
    if got == expected:
        passed += 1
    else:
        failed += 1
        print(f"FAIL {name}\n  expected: {expected!r}\n  got:      {got!r}")


def check_error(name, src, fragment):
    global passed, failed
    try:
        run(src)
        failed += 1
        print(f"FAIL {name}: no error")
    except KError as e:
        if fragment in str(e):
            passed += 1
        else:
            failed += 1
            print(f"FAIL {name}: {e}")


check("math", "say 1 + 2 * 3, 10 / 4, 2 ** 10, 7 % 3", "7 2.5 1024 1")
check("text", 'let n = "K$"\nsay "hi ${n} ${1+1}"', "hi K$ 2")
check("escape $", 'say "cost \\${5}"', "cost ${5}")
check("if/elif", 'let x = 5\nif x > 9 { say "big" }\nelif x > 3 { say "mid" }\nelse { say "small" }', "mid")
check("else next line", 'if false { say 1 }\nelse { say 2 }', "2")
check("while", "let i = 0\nwhile i < 3 { i += 1 }\nsay i", "3")
check("for", "for x in [1,2] { say x }", "1\n2")
check("for idx", 'for i, v in ["a","b"] { say i, v }', "0 a\n1 b")
check("for dict", 'for k, v in {"a": 1} { say k, v }', "a 1")
check("break", "for x in range(10) { if x == 2 { break }\n say x }", "0\n1")
check("fn", "fn add(a, b=10) { return a + b }\nsay add(1), add(1, 2), add(1, b=5)", "11 3 6")
check("implicit return", "fn sq(x) { x * x }\nsay sq(4)", "16")
check("closure", "fn counter() { let n = 0\n fn inc() { n = n + 1\n n }\n inc }\nlet c = counter()\nc()\nsay c()", "2")
check("lambda", "say map([1,2,3], fn(x) { x + 1 })", "[2, 3, 4]")
check("recursion", "fn f(n) { if n < 2 { return n }\n return f(n-1) + f(n-2) }\nsay f(15)", "610")
check("dict", 'let d = {"a": 1, b: 2}\nd.c = 3\nd["a"] = 9\nsay d, d.b, len(d)', '{"a": 9, "b": 2, "c": 3} 2 3')
check("multiline dict", 'let d = {\n  "a": 1,\n  "b": 2\n}\nsay d.a', "1")
check("list methods", "let l = [3,1,2]\nl.push(5)\nsay sort(l), l.len, l.has(5), l.join(\"-\")", "[1, 2, 3, 5] 4 true 3-1-2-5")
check("string methods", 'say "  Hi ".trim().upper(), "a,b".split(","), "abc".has("b")', 'HI ["a", "b"] true')
check("pipe", 'fn twice(t) { t + t }\nsay "ab" -> twice -> upper', "ABAB")
check("pipe args", 'fn add(a, b) { a + b }\nsay 1 -> add(2)', "3")
check("in", 'say 2 in [1,2], "x" in "abc"', "true false")
check("and/or/not", "say true and false, nil or 5, not 0", "false 5 true")
check("arabic", 'خل س = 2\nاذا س == 2 { اطبع "تمام" } والا { اطبع "لا" }', "تمام")
check("nested fn in call", "say map([1,2], fn(x) {\n let y = x * 10\n y })", "[10, 20]")
check("type", 'say type(1), type("a"), type([]), type(nil), type(print)', "number text list nil function")
check("json", 'say from_json(to_json({"a": [1, 2]})).a', "[1, 2]")
check_error("undefined", "say nope", "'nope' is not defined")
check_error("bad op", 'say 1 - "a"', "needs numbers")
check_error("div zero", "say 1 / 0", "divide by zero")
check_error("index", "say [1][5]", "outside")
check_error("unclosed", "if true { say 1", "never closed")
check_error("missing arg", "fn f(a) { a }\nf()", "missing 'a'")

# media in demo mode
tmp = tempfile.mkdtemp()
old = os.getcwd()
os.chdir(tmp)
try:
    p = run('say image("test picture", out="pic.png")')
    assert os.path.exists(os.path.join(tmp, "pic.png")), "image not written"
    passed += 1
    import shutil
    if shutil.which("ffmpeg"):
        run('say video("test clip", seconds=1, out="clip.mp4")')
        assert os.path.getsize(os.path.join(tmp, "clip.mp4")) > 1000
        run('say slideshow(["pic.png", "pic.png"], seconds=1, out="show.mp4")')
        assert os.path.getsize(os.path.join(tmp, "show.mp4")) > 1000
        passed += 2
    out = run('let b = agent("T", "role", tools=[image])\nsay b.ask("make an image of a cat")')
    assert "I used image" in out, out
    passed += 1
finally:
    os.chdir(old)

# real-mode agent loop, with a fake Claude client (no network, no cost)
os.environ["KD_DEMO"] = "0"
os.environ["ANTHROPIC_API_KEY"] = "test"
from kdollar import agents, config  # noqa: E402

config.set_demo(False)
calls = []


def block(**kw):
    return types.SimpleNamespace(**kw)


class FakeMessages:
    def create(self, **kw):
        calls.append(kw)
        if len(calls) == 1:
            return block(stop_reason="tool_use", content=[
                block(type="text", text="let me check"),
                block(type="tool_use", id="t1", name="weather", input={"city": "Muscat"})])
        last = kw["messages"][-1]["content"][0]
        return block(stop_reason="end_turn", content=[block(type="text", text="It is " + last["content"])])


class FakeClient:
    def __init__(self):
        self.beta = types.SimpleNamespace(messages=FakeMessages())


class FakeErr(Exception):
    pass


fake = types.SimpleNamespace(Anthropic=FakeClient, AuthenticationError=FakeErr, NotFoundError=FakeErr,
                             RateLimitError=FakeErr, APIStatusError=FakeErr, APIConnectionError=FakeErr)
agents._sdk = lambda: fake
out = run('fn weather(city) { "Weather for a city"\n return city + " 31C" }\n'
          'let b = agent("N", "be brief", tools=[weather])\nsay b.ask("weather?")\nsay b.turns')
if out == "[N uses weather]\nIt is Muscat 31C\n1" and calls[0]["tools"][0]["input_schema"]["required"] == ["city"] \
        and calls[0]["model"] == agents.DEFAULT_MODEL and calls[0]["system"] == "be brief":
    passed += 1
else:
    failed += 1
    print("FAIL agent loop", repr(out))

print(f"\n{passed} passed, {failed} failed")
sys.exit(1 if failed else 0)
