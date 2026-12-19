// Run: node tests/web_test.mjs  (checks the browser interpreter without a browser)
import { Interpreter, KError, Agent } from "../web/kdollar.js";

let passed = 0, failed = 0;
function fakeHost() {
  const lines = [];
  return {
    lines, files: new Map(),
    print: (t) => lines.push(t), echo: (t) => lines.push(t), showMedia: () => {}, input: async () => "typed",
    setDemo() {}, isDemo: () => true, statusLines: () => [],
    image: async (p) => ({ kind: "image", prompt: p, src: "data:x" }),
    agentAsk: async (agent, m) => { agent.history.push({ role: "user", content: m }); return agent.demoAnswer(m); },
  };
}
async function run(src) { const h = fakeHost(); await new Interpreter(h).run(src); return h.lines.join("\n"); }
async function check(name, src, want) {
  let got; try { got = await run(src); } catch (e) { got = "ERROR " + e; }
  if (got === want) passed++; else { failed++; console.log(`FAIL ${name}\n  want ${JSON.stringify(want)}\n  got  ${JSON.stringify(got)}`); }
}
async function checkErr(name, src, frag) {
  try { await run(src); failed++; console.log(`FAIL ${name}: no error`); }
  catch (e) { if (e instanceof KError && String(e).includes(frag)) passed++; else { failed++; console.log(`FAIL ${name}: ${e}`); } }
}

await check("math", "say 1 + 2 * 3, 10 / 4, 2 ** 10, 7 % 3", "7 2.5 1024 1");
await check("text", 'let n = "K$"\nsay "hi ${n} ${1+1}"', "hi K$ 2");
await check("escape $", 'say "cost \\${5}"', "cost ${5}");
await check("if/elif", 'let x = 5\nif x > 9 { say "big" }\nelif x > 3 { say "mid" }\nelse { say "small" }', "mid");
await check("else next line", "if false { say 1 }\nelse { say 2 }", "2");
await check("while", "let i = 0\nwhile i < 3 { i += 1 }\nsay i", "3");
await check("for idx", 'for i, v in ["a","b"] { say i, v }', "0 a\n1 b");
await check("for dict", 'for k, v in {"a": 1} { say k, v }', "a 1");
await check("break", "for x in range(10) { if x == 2 { break }\n say x }", "0\n1");
await check("fn", "fn add(a, b=10) { return a + b }\nsay add(1), add(1, 2), add(1, b=5)", "11 3 6");
await check("closure", "fn counter() { let n = 0\n fn inc() { n = n + 1\n n }\n inc }\nlet c = counter()\nc()\nsay c()", "2");
await check("lambda", "say map([1,2,3], fn(x) { x + 1 })", "[2, 3, 4]");
await check("recursion", "fn f(n) { if n < 2 { return n }\n return f(n-1) + f(n-2) }\nsay f(15)", "610");
await check("dict", 'let d = {"a": 1, b: 2}\nd.c = 3\nd["a"] = 9\nsay d, d.b, len(d)', '{"a": 9, "b": 2, "c": 3} 2 3');
await check("list methods", 'let l = [3,1,2]\nl.push(5)\nsay sort(l), l.len, l.has(5), l.join("-")', "[1, 2, 3, 5] 4 true 3-1-2-5");
await check("string methods", 'say "  Hi ".trim().upper(), "a,b".split(","), "abc".has("b")', 'HI ["a", "b"] true');
await check("pipe", 'fn twice(t) { t + t }\nsay "ab" -> twice -> upper', "ABAB");
await check("pipe args", "fn add(a, b) { a + b }\nsay 1 -> add(2)", "3");
await check("in", 'say 2 in [1,2], "x" in "abc"', "true false");
await check("and/or/not", "say true and false, nil or 5, not 0", "false 5 true");
await check("arabic", 'خل س = 2\nاذا س == 2 { اطبع "تمام" } والا { اطبع "لا" }', "تمام");
await check("json", 'say from_json(to_json({"a": [1, 2]})).a', "[1, 2]");
await check("input", 'let n = input("name? ")\nsay "hi " + n', "hi typed");
await check("big loop", "let t = 0\nfor i in range(20000) { t += i }\nsay t", "199990000");
await check("agent demo tool", 'fn weather(city) { "w"\n "31C" }\nlet b = agent("N", "r", tools=[weather])\nsay b.ask("weather?")\nsay b.turns', "  [N uses weather]\n[demo] N: I used weather and got: 31C\n1");
await checkErr("undefined", "say nope", "'nope' is not defined");
await checkErr("bad op", 'say 1 - "a"', "needs numbers");
await checkErr("div zero", "say 1 / 0", "divide by zero");
await checkErr("index", "say [1][5]", "outside");
await checkErr("unclosed", "if true { say 1", "never closed");
await checkErr("missing arg", "fn f(a) { a }\nf()", "missing 'a'");
await checkErr("deep recursion", "fn f(n) { f(n + 1) }\nf(0)", "recursion");

// tool specs that go to Claude
const h = fakeHost(); const ip = new Interpreter(h);
await ip.run('fn weather(city, unit="C") { "Weather for a city"\n city }\nlet b = agent("N", "r", tools=[weather, image])');
const spec = ip.globals.get("b").toolSpecs();
if (spec[0].name === "weather" && spec[0].input_schema.required.join() === "city" && spec[0].description === "Weather for a city" && spec[1].name === "image") passed++;
else { failed++; console.log("FAIL tool specs", JSON.stringify(spec)); }

console.log(`\n${passed} passed, ${failed} failed`);
process.exit(failed ? 1 : 0);
