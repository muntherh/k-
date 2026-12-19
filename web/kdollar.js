// K$ for the browser: lexer, parser and an async interpreter.
// Same language as the Python version in /kdollar. Media and agents go through a "host"
// object so the same code runs in demo mode, inside a Claude artifact, or on Vercel.

export const VERSION = "0.2.0";

export class KError extends Error {
  constructor(message, line) { super(message); this.kmsg = message; this.line = line ?? null; }
  toString() { return this.line ? `line ${this.line}: ${this.kmsg}` : this.kmsg; }
}
class ReturnSignal { constructor(v) { this.value = v; } }
class BreakSignal {}
class ContinueSignal {}

// ---------------- lexer ----------------
const KEYWORDS = new Set(["let", "fn", "return", "if", "elif", "else", "while", "for", "in", "break",
  "continue", "say", "true", "false", "nil", "and", "or", "not", "use"]);
export const ARABIC = {
  "خل": "let", "متغير": "let", "دالة": "fn", "ارجع": "return", "اذا": "if", "إذا": "if",
  "والا_اذا": "elif", "وإلا_إذا": "elif", "والا": "else", "وإلا": "else", "طالما": "while", "لكل": "for",
  "في": "in", "توقف": "break", "كمل": "continue", "اطبع": "say", "قول": "say", "صح": "true",
  "خطأ": "false", "غلط": "false", "لاشي": "nil", "و": "and", "او": "or", "أو": "or", "مو": "not",
  "ليس": "not", "استخدم": "use",
};
const OPS = ["**", "==", "!=", "<=", ">=", "+=", "-=", "*=", "/=", "->", "+", "-", "*", "/", "%", "<", ">",
  "=", "(", ")", "[", "]", "{", "}", ",", ".", ":", ";"];
const isStart = (c) => /[\p{L}_$]/u.test(c);
const isPart = (c) => /[\p{L}\p{N}_$]/u.test(c);

export function tokenize(src) {
  const toks = [];
  let i = 0, line = 1, depth = 0;
  const n = src.length;
  const add = (kind, value, l) => toks.push({ kind, value, line: l });
  while (i < n) {
    const ch = src[i];
    if (ch === "#") { while (i < n && src[i] !== "\n") i++; continue; }
    if (ch === "\n") { if (depth === 0) add("NL", "\n", line); i++; line++; continue; }
    if (" \t\r".includes(ch)) { i++; continue; }
    const sl = line;
    if (/[0-9]/.test(ch)) {
      let j = i, dot = false;
      while (j < n && (/[0-9_]/.test(src[j]) || (src[j] === "." && !dot && /[0-9]/.test(src[j + 1] || "")))) {
        if (src[j] === ".") dot = true;
        j++;
      }
      add("NUM", Number(src.slice(i, j).replaceAll("_", "")), sl);
      i = j; continue;
    }
    if (ch === '"' || ch === "'") {
      const triple = src.startsWith(ch.repeat(3), i);
      const q = triple ? ch.repeat(3) : ch;
      let j = i + q.length; const buf = [];
      for (;;) {
        if (j >= n) throw new KError("String never closed", sl);
        if (src.startsWith(q, j)) { j += q.length; break; }
        const c = src[j];
        if (c === "\n") {
          if (!triple) throw new KError('String never closed (use """ for multi-line text)', sl);
          line++;
        }
        if (c === "\\" && j + 1 < n) {
          const x = src[j + 1];
          buf.push({ n: "\n", t: "\t", "\\": "\\", '"': '"', "'": "'", $: "\\$" }[x] ?? "\\" + x);
          j += 2; continue;
        }
        buf.push(c); j++;
      }
      add("STR", buf.join(""), sl); i = j; continue;
    }
    if (isStart(ch)) {
      let j = i;
      while (j < n && isPart(src[j])) j++;
      const w = src.slice(i, j);
      if (KEYWORDS.has(w)) add("KW", w, sl);
      else if (ARABIC[w]) add("KW", ARABIC[w], sl);
      else add("ID", w, sl);
      i = j; continue;
    }
    const op = OPS.find((o) => src.startsWith(o, i));
    if (!op) throw new KError(`Unexpected character ${JSON.stringify(ch)}`, line);
    if (op === "(" || op === "[") depth++;
    if (op === ")" || op === "]") depth = Math.max(0, depth - 1);
    add("OP", op, sl); i += op.length;
  }
  add("NL", "\n", line); add("EOF", null, line);
  return toks;
}

export function openBrackets(src) {
  let toks;
  try { toks = tokenize(src); } catch (e) { return /never closed/.test(e.kmsg) && src.includes('"""') ? 1 : 0; }
  let b = 0;
  for (const t of toks) if (t.kind === "OP") { if ("([{".includes(t.value)) b++; else if (")]}".includes(t.value)) b--; }
  return b;
}

// ---------------- parser ----------------
const N = (kind, line, f) => ({ kind, line, ...f });
const ASSIGN = ["=", "+=", "-=", "*=", "/="];
const CMP = ["==", "!=", "<", ">", "<=", ">="];

class Parser {
  constructor(toks) { this.t = toks; this.p = 0; }
  get tok() { return this.t[this.p]; }
  peek(k = 1) { return this.t[Math.min(this.p + k, this.t.length - 1)]; }
  next() { return this.t[this.p++]; }
  at(kind, v) { const t = this.tok; return t.kind === kind && (v === undefined || t.value === v); }
  atOp(...v) { return this.tok.kind === "OP" && v.includes(this.tok.value); }
  atKw(...v) { return this.tok.kind === "KW" && v.includes(this.tok.value); }
  expect(kind, v, what) {
    if (!this.at(kind, v)) {
      let got = this.tok.kind === "EOF" ? "end of code" : this.tok.value;
      if (got === "\n") got = "end of line";
      throw new KError(`Expected ${what ?? v ?? kind} but found ${JSON.stringify(got)}`, this.tok.line);
    }
    return this.next();
  }
  skipNL() { while (this.at("NL") || this.atOp(";")) this.next(); }
  endOfStmt() { return this.at("NL") || this.atOp("}", ";") || this.at("EOF"); }

  program() { const body = []; this.skipNL(); while (!this.at("EOF")) { body.push(this.statement()); this.skipNL(); } return body; }
  block() {
    const save = this.p; this.skipNL(); if (!this.atOp("{")) this.p = save;
    this.expect("OP", "{", "'{' to start a block");
    const body = []; this.skipNL();
    while (!this.atOp("}")) {
      if (this.at("EOF")) throw new KError("Block never closed: missing '}'", this.tok.line);
      body.push(this.statement()); this.skipNL();
    }
    this.next(); return body;
  }
  statement() {
    const t = this.tok, line = t.line;
    if (t.kind === "KW") {
      switch (t.value) {
        case "let": { this.next(); const name = this.expect("ID", undefined, "a variable name").value;
          this.expect("OP", "=", "'='"); return N("Let", line, { name, value: this.expr() }); }
        case "fn": if (this.peek().kind === "ID") { this.next(); const name = this.next().value;
          const params = this.params(); return N("FnDef", line, { name, params, body: this.block() }); } break;
        case "if": return this.ifStmt();
        case "while": { this.next(); const cond = this.expr(); return N("While", line, { cond, body: this.block() }); }
        case "for": { this.next(); const v = this.expect("ID", undefined, "a loop variable").value; let v2 = null;
          if (this.atOp(",")) { this.next(); v2 = this.expect("ID", undefined, "a second loop variable").value; }
          this.expect("KW", "in", "'in'"); const it = this.expr();
          return N("For", line, { v, v2, it, body: this.block() }); }
        case "return": { this.next(); return N("Return", line, { value: this.endOfStmt() ? null : this.expr() }); }
        case "break": this.next(); return N("Break", line);
        case "continue": this.next(); return N("Continue", line);
        case "say": { this.next(); const values = [];
          if (!this.endOfStmt()) { values.push(this.expr()); while (this.atOp(",")) { this.next(); values.push(this.expr()); } }
          return N("Say", line, { values }); }
        case "use": { this.next(); return N("Use", line, { path: this.expect("STR", undefined, "a file name in quotes").value }); }
      }
    }
    const e = this.expr();
    if (this.atOp(...ASSIGN)) {
      const op = this.next().value;
      if (!["Name", "Index", "Member"].includes(e.kind)) throw new KError("You can only assign to a variable, an item or a field", line);
      return N("Assign", line, { target: e, op, value: this.expr() });
    }
    return N("ExprStmt", line, { expr: e });
  }
  ifStmt() {
    const line = this.tok.line; this.next();
    const cond = this.expr(), body = this.block(); let orelse = null;
    const save = this.p; this.skipNL();
    if (this.atKw("elif")) orelse = [this.ifStmt()];
    else if (this.atKw("else")) { this.next(); orelse = this.atKw("if") ? [this.ifStmt()] : this.block(); }
    else this.p = save;
    return N("If", line, { cond, body, orelse });
  }
  params() {
    this.expect("OP", "(", "'('"); const ps = [];
    while (!this.atOp(")")) {
      const name = this.expect("ID", undefined, "a parameter name").value; let def = null;
      if (this.atOp("=")) { this.next(); def = this.expr(); }
      ps.push([name, def]);
      if (!this.atOp(")")) this.expect("OP", ",", "',' or ')'");
    }
    this.next(); return ps;
  }
  expr() { let l = this.or(); while (this.atOp("->")) { const line = this.next().line; l = N("Pipe", line, { left: l, right: this.or() }); } return l; }
  or() { let l = this.and(); while (this.atKw("or")) { const line = this.next().line; l = N("Logic", line, { op: "or", left: l, right: this.and() }); } return l; }
  and() { let l = this.not(); while (this.atKw("and")) { const line = this.next().line; l = N("Logic", line, { op: "and", left: l, right: this.not() }); } return l; }
  not() { if (this.atKw("not")) { const line = this.next().line; return N("Unary", line, { op: "not", x: this.not() }); } return this.cmp(); }
  cmp() { let l = this.add(); while (this.atOp(...CMP) || this.atKw("in")) { const t = this.next(); l = N("Binary", t.line, { op: t.value, left: l, right: this.add() }); } return l; }
  add() { let l = this.term(); while (this.atOp("+", "-")) { const t = this.next(); l = N("Binary", t.line, { op: t.value, left: l, right: this.term() }); } return l; }
  term() { let l = this.unary(); while (this.atOp("*", "/", "%")) { const t = this.next(); l = N("Binary", t.line, { op: t.value, left: l, right: this.unary() }); } return l; }
  unary() { if (this.atOp("-")) { const line = this.next().line; return N("Unary", line, { op: "-", x: this.unary() }); } return this.power(); }
  power() { const b = this.postfix(); if (this.atOp("**")) { const line = this.next().line; return N("Binary", line, { op: "**", left: b, right: this.unary() }); } return b; }
  postfix() {
    let node = this.primary();
    for (;;) {
      if (this.atOp("(")) { const line = this.tok.line; const [args, kwargs] = this.callArgs(); node = N("Call", line, { fn: node, args, kwargs }); }
      else if (this.atOp("[")) { const line = this.next().line; const index = this.expr(); this.expect("OP", "]", "']'"); node = N("Index", line, { obj: node, index }); }
      else if (this.atOp(".")) { const line = this.next().line; const nm = this.next();
        if (nm.kind !== "ID" && nm.kind !== "KW") throw new KError("Expected a name after '.'", line);
        node = N("Member", line, { obj: node, name: nm.value }); }
      else return node;
    }
  }
  callArgs() {
    this.expect("OP", "("); const args = [], kwargs = [];
    while (!this.atOp(")")) {
      if (this.at("ID") && this.peek().kind === "OP" && this.peek().value === "=") {
        const name = this.next().value; this.next(); kwargs.push([name, this.expr()]);
      } else {
        if (kwargs.length) throw new KError("Put plain values before named ones like size=...", this.tok.line);
        args.push(this.expr());
      }
      if (!this.atOp(")")) this.expect("OP", ",", "',' or ')'");
    }
    this.next(); return [args, kwargs];
  }
  primary() {
    const t = this.tok, line = t.line;
    if (t.kind === "NUM") { this.next(); return N("Lit", line, { value: t.value }); }
    if (t.kind === "STR") { this.next(); return stringNode(t.value, line); }
    if (t.kind === "KW") {
      if (["true", "false", "nil"].includes(t.value)) { this.next(); return N("Lit", line, { value: { true: true, false: false, nil: null }[t.value] }); }
      if (t.value === "fn") { this.next(); const params = this.params(); return N("Lambda", line, { params, body: this.block() }); }
    }
    if (t.kind === "ID") { this.next(); return N("Name", line, { name: t.value }); }
    if (this.atOp("(")) { this.next(); const e = this.expr(); this.expect("OP", ")", "')'"); return e; }
    if (this.atOp("[")) {
      this.next(); const items = []; this.skipNL();
      while (!this.atOp("]")) { items.push(this.expr()); this.skipNL(); if (!this.atOp("]")) { this.expect("OP", ",", "',' or ']'"); this.skipNL(); } }
      this.next(); return N("List", line, { items });
    }
    if (this.atOp("{")) {
      this.next(); const pairs = []; this.skipNL();
      while (!this.atOp("}")) {
        const kt = this.tok; let key;
        if ((kt.kind === "ID" || kt.kind === "KW") && this.peek().kind === "OP" && this.peek().value === ":") { this.next(); key = N("Lit", kt.line, { value: kt.value }); }
        else key = this.expr();
        this.expect("OP", ":", "':'"); this.skipNL(); pairs.push([key, this.expr()]); this.skipNL();
        if (!this.atOp("}")) { this.expect("OP", ",", "',' or '}'"); this.skipNL(); }
      }
      this.next(); return N("Dict", line, { pairs });
    }
    let got = t.kind === "EOF" ? "end of code" : t.value; if (got === "\n") got = "end of line";
    throw new KError(`Did not expect ${JSON.stringify(got)} here`, line);
  }
}

function stringNode(text, line) {
  if (!text.includes("${")) return N("Lit", line, { value: text.replaceAll("\\$", "$") });
  const parts = []; let i = 0, buf = "";
  while (i < text.length) {
    if (text.startsWith("\\$", i)) { buf += "$"; i += 2; continue; }
    if (text.startsWith("${", i)) {
      let d = 1, j = i + 2;
      while (j < text.length && d) { if (text[j] === "{") d++; else if (text[j] === "}") d--; j++; }
      if (d) throw new KError("'${' in a string was never closed with '}'", line);
      if (buf) { parts.push(N("Lit", line, { value: buf })); buf = ""; }
      const sub = new Parser(tokenize(text.slice(i + 2, j - 1))); sub.skipNL();
      parts.push(sub.expr()); i = j; continue;
    }
    buf += text[i++];
  }
  if (buf) parts.push(N("Lit", line, { value: buf }));
  return N("Interp", line, { parts });
}

export const parse = (src) => new Parser(tokenize(src)).program();

// ---------------- values ----------------
export class KFunction {
  constructor(name, params, body, closure) {
    this.name = name || "fn"; this.params = params; this.body = body; this.closure = closure;
    const f = body[0];
    this.doc = f && f.kind === "ExprStmt" && f.expr.kind === "Lit" && typeof f.expr.value === "string" ? f.expr.value : null;
  }
  toString() { return `<fn ${this.name}(${this.params.map((p) => p[0]).join(", ")})>`; }
}
export class Builtin {
  constructor(name, fn, doc = "") { this.name = name; this.fn = fn; this.doc = doc; }
  toString() { return `<built-in ${this.name}>`; }
}
export class Media {
  // kind: "image" | "video" ; src: url (data:, blob:, https:) or null ; frames: images for an animated demo
  constructor(kind, prompt, src, extra = {}) { Object.assign(this, { kind, prompt, src }, extra); this.kType = kind; }
  toString() { return `<${this.kind}: ${this.prompt}>`; }
}

class Env {
  constructor(parent = null) { this.vars = new Map(); this.parent = parent; }
  find(n) { let e = this; while (e) { if (e.vars.has(n)) return e; e = e.parent; } return null; }
  get(n, line) { const e = this.find(n); if (!e) throw new KError(`'${n}' is not defined (use: let ${n} = ...)`, line); return e.vars.get(n); }
  define(n, v) { this.vars.set(n, v); }
  set(n, v) { (this.find(n) || this).vars.set(n, v); }
}

const isNum = (v) => typeof v === "number";
export function display(v) {
  if (v === null || v === undefined) return "nil";
  if (v === true) return "true";
  if (v === false) return "false";
  if (isNum(v)) return Number.isInteger(v) ? String(v) : String(Math.round(v * 1e10) / 1e10);
  if (typeof v === "string") return v;
  if (Array.isArray(v)) return "[" + v.map(show).join(", ") + "]";
  if (v instanceof Map) return "{" + [...v].map(([k, x]) => `${show(k)}: ${show(x)}`).join(", ") + "}";
  return String(v);
}
export function show(v) { return typeof v === "string" ? '"' + v.replaceAll('"', '\\"') + '"' : display(v); }
export function typeName(v) {
  if (v === null || v === undefined) return "nil";
  if (typeof v === "boolean") return "bool";
  if (isNum(v)) return "number";
  if (typeof v === "string") return "text";
  if (Array.isArray(v)) return "list";
  if (v instanceof Map) return "dict";
  if (v instanceof KFunction || v instanceof Builtin) return "function";
  return v.kType || "object";
}
export function truthy(v) {
  if (v === null || v === undefined || v === false) return false;
  if (isNum(v)) return v !== 0;
  if (typeof v === "string" || Array.isArray(v)) return v.length > 0;
  if (v instanceof Map) return v.size > 0;
  return true;
}
function equal(a, b) {
  if (Array.isArray(a) && Array.isArray(b)) return a.length === b.length && a.every((x, i) => equal(x, b[i]));
  if (a instanceof Map && b instanceof Map) return a.size === b.size && [...a].every(([k, v]) => b.has(k) && equal(v, b.get(k)));
  return a === b;
}
function compare(a, b) {
  if ((isNum(a) && isNum(b)) || (typeof a === "string" && typeof b === "string")) return a < b ? -1 : a > b ? 1 : 0;
  return null;
}
function contains(container, x) {
  if (typeof container === "string") return container.includes(display(x));
  if (Array.isArray(container)) return container.some((y) => equal(x, y));
  if (container instanceof Map) return container.has(x);
  return null;
}

// ---------------- interpreter ----------------
export class Interpreter {
  constructor(host) {
    this.host = host;
    this.globals = new Env();
    this.files = host.files || new Map(); // a small in-memory disk for read/write/use
    this.steps = 0;
    this.stopped = false;
    for (const [name, fn, doc] of builtins(this)) this.globals.define(name, new Builtin(name, fn, doc));
  }
  stop() { this.stopped = true; }
  write(text) { this.host.print(text); }

  async run(src, { echo = false } = {}) {
    this.stopped = false;
    const tree = parse(src);
    let last = null;
    for (const node of tree) {
      if (node.kind === "ExprStmt") {
        last = await this.eval(node.expr, this.globals);
        if (echo && last !== null && last !== undefined && !(last instanceof KFunction) && !(last instanceof Builtin) && !(last instanceof Media)) this.host.echo(show(last));
      } else { await this.exec(node, this.globals); last = null; }
    }
    return last;
  }

  async tick(line) {
    if (this.stopped) throw new KError("Stopped", line);
    if (++this.steps % 2000 === 0) await new Promise((r) => setTimeout(r, 0)); // keep the page responsive
  }

  async block(body, env) { for (const n of body) await this.exec(n, env); }

  async exec(node, env) {
    await this.tick(node.line);
    switch (node.kind) {
      case "ExprStmt": await this.eval(node.expr, env); return;
      case "Let": env.define(node.name, await this.eval(node.value, env)); return;
      case "Assign": return this.assign(node, env);
      case "Say": {
        const vals = [];
        for (const v of node.values) vals.push(await this.eval(v, env));
        if (vals.length === 1 && vals[0] instanceof Media) return this.host.showMedia(vals[0]);
        this.write(vals.map(display).join(" ")); return;
      }
      case "FnDef": env.define(node.name, new KFunction(node.name, node.params, node.body, env)); return;
      case "If":
        if (truthy(await this.eval(node.cond, env))) await this.block(node.body, new Env(env));
        else if (node.orelse) await this.block(node.orelse, new Env(env));
        return;
      case "While":
        while (truthy(await this.eval(node.cond, env))) {
          try { await this.block(node.body, new Env(env)); }
          catch (e) { if (e instanceof BreakSignal) break; if (e instanceof ContinueSignal) continue; throw e; }
        }
        return;
      case "For": {
        const it = await this.eval(node.it, env); let seq;
        if (it instanceof Map) seq = node.v2 ? [...it] : [...it.keys()];
        else if (Array.isArray(it) || typeof it === "string") seq = node.v2 ? [...it].map((x, i) => [i, x]) : [...it];
        else throw new KError(`Can't loop over a ${typeName(it)}`, node.line);
        for (const item of seq) {
          const s = new Env(env);
          if (node.v2) { s.define(node.v, item[0]); s.define(node.v2, item[1]); } else s.define(node.v, item);
          try { await this.block(node.body, s); }
          catch (e) { if (e instanceof BreakSignal) break; if (e instanceof ContinueSignal) continue; throw e; }
        }
        return;
      }
      case "Return": throw new ReturnSignal(node.value ? await this.eval(node.value, env) : null);
      case "Break": throw new BreakSignal();
      case "Continue": throw new ContinueSignal();
      case "Use": {
        let p = node.path; if (!this.files.has(p) && this.files.has(p + ".kd")) p += ".kd";
        if (!this.files.has(p)) throw new KError(`File not found: ${node.path}`, node.line);
        const tree = parse(this.files.get(p));
        for (const n of tree) await this.exec(n, this.globals);
        return;
      }
    }
    throw new KError(`Unknown statement ${node.kind}`, node.line);
  }

  async assign(node, env) {
    let value = await this.eval(node.value, env);
    const t = node.target;
    if (node.op !== "=") value = this.binary(node.op[0], await this.eval(t, env), value, node.line);
    if (t.kind === "Name") return env.set(t.name, value);
    const obj = await this.eval(t.obj, env);
    if (t.kind === "Index") {
      const idx = await this.eval(t.index, env);
      if (Array.isArray(obj)) {
        const i = idx < 0 ? obj.length + idx : idx;
        if (!Number.isInteger(i) || i < 0 || i >= obj.length) throw new KError(`Index ${display(idx)} is outside the list (size ${obj.length})`, node.line);
        obj[i] = value;
      } else if (obj instanceof Map) obj.set(idx, value);
      else throw new KError(`Can't set items on a ${typeName(obj)}`, node.line);
    } else {
      if (obj instanceof Map) obj.set(t.name, value);
      else throw new KError(`Can't set .${t.name} on a ${typeName(obj)}`, node.line);
    }
  }

  async eval(node, env) {
    switch (node.kind) {
      case "Lit": return node.value;
      case "Name": return env.get(node.name, node.line);
      case "Interp": { let s = ""; for (const p of node.parts) s += display(await this.eval(p, env)); return s; }
      case "Binary": {
        const a = await this.eval(node.left, env), b = await this.eval(node.right, env);
        if (node.op === "in") { const r = contains(b, a); if (r === null) throw new KError(`Can't look inside a ${typeName(b)}`, node.line); return r; }
        return this.binary(node.op, a, b, node.line);
      }
      case "Logic": {
        const l = await this.eval(node.left, env);
        if (node.op === "and") return truthy(l) ? this.eval(node.right, env) : l;
        return truthy(l) ? l : this.eval(node.right, env);
      }
      case "Unary": {
        const v = await this.eval(node.x, env);
        if (node.op === "not") return !truthy(v);
        if (!isNum(v)) throw new KError(`Can't make a ${typeName(v)} negative`, node.line);
        return -v;
      }
      case "List": { const out = []; for (const x of node.items) out.push(await this.eval(x, env)); return out; }
      case "Dict": { const m = new Map(); for (const [k, v] of node.pairs) m.set(await this.eval(k, env), await this.eval(v, env)); return m; }
      case "Index": return this.index(await this.eval(node.obj, env), await this.eval(node.index, env), node.line);
      case "Member": return this.member(await this.eval(node.obj, env), node.name, node.line);
      case "Call": {
        const fn = await this.eval(node.fn, env);
        const args = []; for (const a of node.args) args.push(await this.eval(a, env));
        const kw = {}; for (const [k, v] of node.kwargs) kw[k] = await this.eval(v, env);
        return this.call(fn, args, kw, node.line);
      }
      case "Pipe": {
        const value = await this.eval(node.left, env), r = node.right;
        if (r.kind === "Call") {
          const fn = await this.eval(r.fn, env);
          const args = [value]; for (const a of r.args) args.push(await this.eval(a, env));
          const kw = {}; for (const [k, v] of r.kwargs) kw[k] = await this.eval(v, env);
          return this.call(fn, args, kw, node.line);
        }
        return this.call(await this.eval(r, env), [value], {}, node.line);
      }
      case "Lambda": return new KFunction(null, node.params, node.body, env);
    }
    throw new KError(`Unknown expression ${node.kind}`, node.line);
  }

  needNums(op, a, b, line) { if (!isNum(a) || !isNum(b)) throw new KError(`'${op}' needs numbers, got a ${typeName(a)} and a ${typeName(b)}`, line); }
  binary(op, a, b, line) {
    switch (op) {
      case "+":
        if (typeof a === "string" || typeof b === "string") return display(a) + display(b);
        if (Array.isArray(a) && Array.isArray(b)) return a.concat(b);
        if (a instanceof Map && b instanceof Map) return new Map([...a, ...b]);
        this.needNums(op, a, b, line); return a + b;
      case "-": this.needNums(op, a, b, line); return a - b;
      case "*":
        if (typeof a === "string" && Number.isInteger(b)) return a.repeat(Math.max(0, b));
        if (Array.isArray(a) && Number.isInteger(b)) return Array.from({ length: Math.max(0, b) }, () => a).flat();
        this.needNums(op, a, b, line); return a * b;
      case "/": this.needNums(op, a, b, line); if (b === 0) throw new KError("Can't divide by zero", line); return a / b;
      case "%": this.needNums(op, a, b, line); if (b === 0) throw new KError("Can't divide by zero", line); return ((a % b) + b) % b;
      case "**": this.needNums(op, a, b, line); return a ** b;
      case "==": return equal(a, b);
      case "!=": return !equal(a, b);
      default: {
        const c = compare(a, b);
        if (c === null) throw new KError(`Can't use '${op}' between a ${typeName(a)} and a ${typeName(b)}`, line);
        return { "<": c < 0, ">": c > 0, "<=": c <= 0, ">=": c >= 0 }[op];
      }
    }
  }
  index(obj, idx, line) {
    if (Array.isArray(obj) || typeof obj === "string") {
      if (!isNum(idx)) throw new KError("List positions must be numbers", line);
      const i = Math.trunc(idx < 0 ? obj.length + idx : idx);
      if (i < 0 || i >= obj.length) throw new KError(`Position ${display(idx)} is outside (size ${obj.length})`, line);
      return obj[i];
    }
    if (obj instanceof Map) { if (!obj.has(idx)) throw new KError(`Key ${show(idx)} not found`, line); return obj.get(idx); }
    throw new KError(`Can't use [ ] on a ${typeName(obj)}`, line);
  }
  member(obj, name, line) {
    if (obj instanceof Map && obj.has(name)) return obj.get(name);
    const m = methodFor(this, obj, name);
    if (m !== undefined) return m;
    if (obj && typeof obj.kMember === "function") { const v = obj.kMember(this, name); if (v !== undefined) return v; }
    if (obj instanceof Map) throw new KError(`Key '${name}' not found`, line);
    throw new KError(`A ${typeName(obj)} has no '.${name}'`, line);
  }
  async call(fn, args, kw, line) {
    if (fn instanceof KFunction) return this.callFunction(fn, args, kw, line);
    if (fn instanceof Builtin) {
      try { return await fn.fn(args, kw, line); }
      catch (e) {
        if (e instanceof KError) { if (e.line === null) e.line = line; throw e; }
        if (e instanceof ReturnSignal || e instanceof BreakSignal || e instanceof ContinueSignal) throw e;
        throw new KError(`${fn.name}(): ${e.message || e}`, line);
      }
    }
    throw new KError(`A ${typeName(fn)} can't be called like a function`, line);
  }
  async callFunction(f, args, kw, line) {
    if (args.length > f.params.length) throw new KError(`${f.name}() takes ${f.params.length} values but got ${args.length}`, line);
    kw = { ...kw };
    const s = new Env(f.closure);
    for (let i = 0; i < f.params.length; i++) {
      const [p, def] = f.params[i];
      if (i < args.length) s.define(p, args[i]);
      else if (p in kw) { s.define(p, kw[p]); delete kw[p]; }
      else if (def) s.define(p, await this.eval(def, f.closure));
      else throw new KError(`${f.name}() is missing '${p}'`, line);
    }
    const extra = Object.keys(kw); if (extra.length) throw new KError(`${f.name}() has no option '${extra[0]}'`, line);
    if (++this.depth > 800) { this.depth = 0; throw new KError("Too much recursion (a function keeps calling itself)", line); }
    try {
      const body = f.body;
      for (let j = 0; j < body.length; j++) {
        const n = body[j];
        if (j === body.length - 1 && n.kind === "ExprStmt") return await this.eval(n.expr, s);
        await this.exec(n, s);
      }
      return null;
    } catch (e) {
      if (e instanceof ReturnSignal) return e.value;
      if (e instanceof BreakSignal || e instanceof ContinueSignal) throw new KError("break/continue used outside a loop", line);
      throw e;
    } finally { this.depth--; }
  }
}
Interpreter.prototype.depth = 0;

// ---------------- methods ----------------
function methodFor(ip, obj, name) {
  if (name === "len" && (typeof obj === "string" || Array.isArray(obj))) return obj.length;
  if (name === "len" && obj instanceof Map) return obj.size;
  const b = (fn) => new Builtin(name, (a, kw) => fn(...a));
  if (typeof obj === "string") {
    const t = {
      upper: () => obj.toUpperCase(), lower: () => obj.toLowerCase(), trim: () => obj.trim(),
      split: (sep) => (sep === undefined || sep === null ? obj.trim().split(/\s+/).filter(Boolean) : obj.split(sep)),
      replace: (a, c) => obj.replaceAll(a, c), has: (x) => obj.includes(x), starts: (x) => obj.startsWith(x),
      ends: (x) => obj.endsWith(x), find: (x) => obj.indexOf(x),
    };
    return t[name] ? b(t[name]) : undefined;
  }
  if (Array.isArray(obj)) {
    const t = {
      push: (x) => (obj.push(x), obj), pop: (i) => (i === undefined ? obj.pop() : obj.splice(i, 1)[0]),
      has: (x) => contains(obj, x), find: (x) => obj.findIndex((y) => equal(x, y)),
      first: () => obj[0] ?? null, last: () => obj[obj.length - 1] ?? null,
      join: (sep = "") => obj.map(display).join(sep),
      map: async (f) => { const o = []; for (const x of obj) o.push(await ip.call(f, [x], {}, null)); return o; },
      filter: async (f) => { const o = []; for (const x of obj) if (truthy(await ip.call(f, [x], {}, null))) o.push(x); return o; },
    };
    return t[name] ? b(t[name]) : undefined;
  }
  if (obj instanceof Map) {
    const t = {
      keys: () => [...obj.keys()], values: () => [...obj.values()], has: (k) => obj.has(k),
      get: (k, d = null) => (obj.has(k) ? obj.get(k) : d), remove: (k) => { const v = obj.get(k) ?? null; obj.delete(k); return v; },
    };
    return t[name] ? b(t[name]) : undefined;
  }
  return undefined;
}

// ---------------- built-in functions ----------------
const num = (v, what = "value") => { if (!isNum(v)) throw new KError(`${what} must be a number`); return v; };
function toJS(v) {
  if (v instanceof Map) return Object.fromEntries([...v].map(([k, x]) => [display(k), toJS(x)]));
  if (Array.isArray(v)) return v.map(toJS);
  if (v instanceof Media) return String(v);
  return v;
}
function fromJS(v) {
  if (Array.isArray(v)) return v.map(fromJS);
  if (v && typeof v === "object") return new Map(Object.entries(v).map(([k, x]) => [k, fromJS(x)]));
  return v;
}

function builtins(ip) {
  const call = (f, ...a) => ip.call(f, a, {}, null);
  const H = ip.host;
  const list = [
    ["print", (a) => ip.write(a.map(display).join(" ")), "print(a, b, ...) - same as say"],
    ["len", (a) => { const v = a[0]; if (v instanceof Map) return v.size; if (typeof v === "string" || Array.isArray(v)) return v.length; throw new KError(`len() doesn't work on a ${typeName(v)}`); }, "len(x)"],
    ["str", (a) => display(a[0]), "str(x) - turn anything into text"],
    ["num", (a) => { if (isNum(a[0])) return a[0]; const n = Number(String(a[0]).trim()); if (Number.isNaN(n) || String(a[0]).trim() === "") throw new KError(`Can't turn ${JSON.stringify(display(a[0]))} into a number`); return n; }, "num(x) - text to number"],
    ["int", (a) => Math.trunc(isNum(a[0]) ? a[0] : Number(a[0])), "int(x)"],
    ["round", (a) => { const d = a[1] ?? 0, f = 10 ** d; return Math.round(num(a[0]) * f) / f; }, "round(x, digits=0)"],
    ["range", (a) => { const n = a.map((x) => num(x)); let [s, e, st] = n.length === 1 ? [0, n[0], 1] : [n[0], n[1], n[2] ?? 1]; if (!st) throw new KError("range() step can't be 0"); const o = []; for (let i = s; st > 0 ? i < e : i > e; i += st) o.push(i); return o; }, "range(end) / range(start, end, step)"],
    ["type", (a) => typeName(a[0]), "type(x)"],
    ["input", (a) => H.input(a.length ? display(a[0]) : ""), "input(question) - ask the person to type something"],
    ["push", (a) => (a[0].push(a[1]), a[0]), "push(list, value)"],
    ["pop", (a) => { if (!a[0].length) throw new KError("pop() on an empty list"); return a[0].pop(); }, "pop(list)"],
    ["keys", (a) => [...a[0].keys()], "keys(dict)"],
    ["values", (a) => [...a[0].values()], "values(dict)"],
    ["join", (a) => a[0].map(display).join(a[1] ?? ""), "join(list, sep='')"],
    ["split", (a) => (a[1] == null ? a[0].trim().split(/\s+/).filter(Boolean) : a[0].split(a[1])), "split(text, sep)"],
    ["upper", (a) => a[0].toUpperCase(), "upper(text)"],
    ["lower", (a) => a[0].toLowerCase(), "lower(text)"],
    ["trim", (a) => a[0].trim(), "trim(text)"],
    ["replace", (a) => a[0].replaceAll(a[1], a[2]), "replace(text, old, new)"],
    ["has", (a) => contains(a[0], a[1]), "has(container, value)"],
    ["read", (a) => { if (!ip.files.has(a[0])) throw new KError(`File not found: ${a[0]}`); return ip.files.get(a[0]); }, "read(name) - read a saved text"],
    ["write", (a) => { ip.files.set(a[0], display(a[1])); return a[0]; }, "write(name, text) - save a text (in this page)"],
    ["append", (a) => { ip.files.set(a[0], (ip.files.get(a[0]) ?? "") + display(a[1])); return a[0]; }, "append(name, text)"],
    ["exists", (a) => ip.files.has(a[0]), "exists(name)"],
    ["files", () => [...ip.files.keys()].sort(), "files() - saved texts"],
    ["time", () => Date.now() / 1000, "time() - seconds since 1970"],
    ["now", () => { const d = new Date(), p = (x) => String(x).padStart(2, "0"); return `${d.getFullYear()}-${p(d.getMonth() + 1)}-${p(d.getDate())} ${p(d.getHours())}:${p(d.getMinutes())}`; }, "now()"],
    ["sleep", (a) => new Promise((r) => setTimeout(r, num(a[0]) * 1000)), "sleep(seconds)"],
    ["random", (a) => (a.length === 2 ? Math.floor(Math.random() * (a[1] - a[0] + 1)) + a[0] : Math.random()), "random() / random(min, max)"],
    ["choice", (a) => { if (!a[0]?.length) throw new KError("choice() needs a list with something in it"); return a[0][Math.floor(Math.random() * a[0].length)]; }, "choice(list)"],
    ["map", async (a) => { const o = []; for (const x of a[0]) o.push(await call(a[1], x)); return o; }, "map(list, fn)"],
    ["filter", async (a) => { const o = []; for (const x of a[0]) if (truthy(await call(a[1], x))) o.push(x); return o; }, "filter(list, fn)"],
    ["sort", async (a) => {
      const l = [...a[0]];
      if (a[1]) { const keys = []; for (const x of l) keys.push([await call(a[1], x), x]); keys.sort((p, q) => compare(p[0], q[0]) ?? 0); return keys.map((k) => k[1]); }
      return l.sort((p, q) => { const c = compare(p, q); if (c === null) throw new KError("sort() can't compare these values"); return c; });
    }, "sort(list, key_fn?)"],
    ["reverse", (a) => (typeof a[0] === "string" ? [...a[0]].reverse().join("") : [...a[0]].reverse()), "reverse(list_or_text)"],
    ["sum", (a) => a[0].reduce((s, x) => s + num(x), 0), "sum(list)"],
    ["min", (a) => Math.min(...(a.length === 1 ? a[0] : a)), "min(list)"],
    ["max", (a) => Math.max(...(a.length === 1 ? a[0] : a)), "max(list)"],
    ["abs", (a) => Math.abs(num(a[0])), "abs(x)"],
    ["sqrt", (a) => Math.sqrt(num(a[0])), "sqrt(x)"],
    ["to_json", (a, kw) => JSON.stringify(toJS(a[0]), null, kw.pretty ? 2 : 0), "to_json(value, pretty=true)"],
    ["from_json", (a) => { try { return fromJS(JSON.parse(a[0])); } catch (e) { throw new KError(`Not valid JSON: ${e.message}`); } }, "from_json(text)"],
    ["error", (a) => { throw new KError(a.length ? display(a[0]) : "error"); }, "error(message)"],
    ["help", (a) => {
      if (a.length) { ip.write(a[0]?.doc || `No help written for ${display(a[0])}`); return null; }
      const names = [...ip.globals.vars].filter(([, v]) => v instanceof Builtin).map(([k]) => k).sort();
      ip.write("Built-in functions: " + names.join(", ")); ip.write("Try: help(image)"); return null;
    }, "help() or help(function)"],

    // ----- media -----
    ["image", async (a, kw) => {
      if (!a.length) throw new KError('image() needs a prompt, e.g. image("a cat on the moon")');
      const m = await H.image(display(a[0]), { size: kw.size ?? "square" });
      H.showMedia(m); return m;
    }, 'image(prompt, size="square|wide|tall") - make a picture'],
    ["video", async (a, kw) => {
      if (!a.length) throw new KError('video() needs a prompt, e.g. video("waves at sunset")');
      const start = kw.image instanceof Media ? kw.image : null;
      const m = await H.video(display(a[0]), { seconds: kw.seconds ?? 5, size: kw.size ?? "wide", image: start });
      H.showMedia(m); return m;
    }, 'video(prompt, seconds=5, size="wide|tall|square", image=start_picture) - make a video'],
    ["slideshow", (a, kw) => {
      const pics = a[0];
      if (!Array.isArray(pics) || !pics.length || !pics.every((p) => p instanceof Media && p.kind === "image")) throw new KError("slideshow() needs a list of pictures made with image()");
      const m = new Media("video", "slideshow", null, { frames: pics.map((p) => p.src), seconds: (kw.seconds ?? 2) * pics.length, size: kw.size ?? "wide" });
      H.showMedia(m); return m;
    }, "slideshow([pictures], seconds=2) - turn pictures into a video"],
    ["caption", async (a) => {
      if (!(a[0] instanceof Media) || a[0].kind !== "image") throw new KError('caption(picture, "text") needs a picture made with image()');
      const m = await H.caption(a[0], display(a[1] ?? "")); H.showMedia(m); return m;
    }, 'caption(picture, "text") - write text on a picture'],
    ["view", (a) => { if (!(a[0] instanceof Media)) throw new KError("view() needs a picture or video"); H.showMedia(a[0]); return a[0]; }, "view(media) - show it again"],
    ["demo", (a) => { if (a.length) H.setDemo(truthy(a[0])); return H.isDemo(); }, "demo(true/false) - force demo mode; demo() shows the state"],
    ["status", () => { for (const l of H.statusLines()) ip.write(l); return null; }, "status() - which real services this page can use"],

    // ----- agents -----
    ["agent", (a, kw) => {
      const name = a.length ? display(a[0]) : kw.name ?? "agent";
      const role = a.length > 1 ? display(a[1]) : kw.role ?? "You are a helpful assistant. Answer briefly.";
      let tools = a.length > 2 ? a[2] : kw.tools ?? [];
      if (!Array.isArray(tools)) tools = [tools];
      return new Agent(ip, name, role, tools, kw.model ?? null);
    }, "agent(name, role, tools=[fn1, fn2]) - make an AI agent"],
    ["ask", (a) => { if (!(a[0] instanceof Agent)) throw new KError('ask(agent, "message") - make one first with agent("name", "role")'); return a[0].ask(a[1]); }, "ask(agent, message)"],
    ["ai", (a, kw) => { if (!a.length) throw new KError('ai("question") needs a question'); return new Agent(ip, "ai", kw.role ?? "You are a helpful assistant. Answer briefly.", kw.tools ?? [], kw.model ?? null).ask(a[0]); }, 'ai("question") - one quick answer, no memory'],
    ["chain", async (a) => {
      let r = a[1];
      for (const ag of a[0]) { if (!(ag instanceof Agent)) throw new KError("chain() needs a list of agents"); ip.write(`  → ${ag.name}`); r = await ag.ask(r); }
      return r;
    }, "chain([agent1, agent2], task) - each agent works on the previous answer"],
  ];
  return list;
}

// ---------------- agents ----------------
const BUILTIN_PARAMS = { image: ["prompt"], video: ["prompt"], caption: ["picture", "text"], now: [], random: [], read: ["name"] };

export class Agent {
  constructor(ip, name, role, tools, model) {
    this.ip = ip; this.name = name; this.role = role; this.model = model; this.history = []; this.kType = "agent";
    this.tools = new Map();
    tools.forEach((f, i) => {
      let params, required, doc;
      if (f instanceof KFunction) { params = f.params.map((p) => p[0]); required = f.params.filter((p) => !p[1]).map((p) => p[0]); doc = f.doc || `K$ function ${f.name}(${params.join(", ")})`; }
      else if (f instanceof Builtin) { params = BUILTIN_PARAMS[f.name] ?? ["input"]; required = [...params]; doc = f.doc || f.name; }
      else throw new KError("tools=[...] must be a list of functions");
      let api = f.name.replace(/[^A-Za-z0-9_-]/g, "_").replace(/^_+|_+$/g, "").slice(0, 60) || `tool_${i}`;
      if (this.tools.has(api)) api = `${api}_${i}`;
      this.tools.set(api, { f, params, required, doc });
    });
  }
  toString() { return `<agent ${this.name}>`; }
  kMember(ip, name) {
    if (name === "ask") return new Builtin("ask", (a) => this.ask(a[0] ?? ""), "agent.ask(message)");
    if (name === "reset") return new Builtin("reset", () => { this.history = []; return null; }, "agent.reset()");
    if (name === "name") return this.name;
    if (name === "role") return this.role;
    if (name === "tools") return [...this.tools.keys()];
    if (name === "turns") return this.history.filter((m) => m.role === "user" && typeof m.content === "string").length;
    return undefined;
  }
  toolSpecs() {
    return [...this.tools].map(([name, t]) => ({
      name, description: t.doc,
      input_schema: { type: "object", properties: Object.fromEntries(t.params.map((p) => [p, { type: "string", description: p }])), required: t.required },
    }));
  }
  async runTool(name, input) {
    const t = this.tools.get(name);
    if (!t) throw new KError(`unknown tool ${name}`);
    this.ip.write(`  [${this.name} uses ${name}]`);
    const args = t.params.filter((p) => input && p in input).map((p) => input[p]);
    const out = await this.ip.call(t.f, args, {}, null);
    return out instanceof Media ? `made a ${out.kind}: ${out.prompt}` : display(out);
  }
  async ask(message) {
    message = display(message);
    return this.ip.host.agentAsk(this, message);
  }
  demoAnswer(message) {
    const low = message.toLowerCase();
    for (const [api, t] of this.tools) {
      if (low.includes(api.toLowerCase()) || low.includes(String(t.f.name).toLowerCase())) {
        return (async () => {
          this.ip.write(`  [${this.name} uses ${api}]`);
          let out;
          try { out = await this.ip.call(t.f, t.required.map(() => message), {}, null); }
          catch (e) { out = `(tool error: ${e instanceof KError ? e.kmsg : e})`; }
          return `[demo] ${this.name}: I used ${api} and got: ${out instanceof Media ? out.prompt : display(out)}`;
        })();
      }
    }
    return `[demo ${this.name}] ${message.slice(0, 100)}`;
  }
}

export const EXAMPLES = {
  "hello.kd": `# K$ - first program
let name = "Munther"
let year = 2026
say "Hello \${name}! Welcome to K$ in \${year}"

let langs = ["K$", "Python", "C++"]
push(langs, "JavaScript")
say "I know \${len(langs)} languages:", langs.join(", ")

let me = {"name": name, "city": "Muscat"}
say me.name, "lives in", me.city
`,
  "logic.kd": `# functions, conditions and loops
fn grade(score) {
  if score >= 90 { return "A" }
  elif score >= 80 { return "B" }
  else { return "keep going" }
}

for s in [95, 83, 40] {
  say s, "->", grade(s)
}

# the last line of a function is its answer
fn square(x) { x * x }
say "squares:", map(range(1, 6), square)

for i, fruit in ["date", "mango", "banana"] {
  say "\${i + 1}. \${fruit}"
}

let total = 0
for n in range(1, 101) { total += n }
say "1 + 2 + ... + 100 =", total

# pipes send a value through functions
"k dollar" -> upper -> print
`,
  "images.kd": `# pictures: free demo pictures here, real ones when a key is set up
let pic = image("a golden falcon flying over Muscat at sunset", size="wide")
let poster = caption(pic, "K$ Studio")

for idea in ["a robot drinking karak tea", "a desert night full of stars"] {
  image(idea)
}
`,
  "video.kd": `# videos and slideshows
video("waves hitting the rocks at Qurum beach", seconds=4)

let pics = [image("sunrise over the mountains"), image("busy souq at noon"), image("city lights at night")]
slideshow(pics, seconds=2)
`,
  "agent.kd": `# agents remember the chat and can use your functions as tools
fn weather(city) {
  "Get the weather for a city. The first text line is what the agent reads."
  let data = {"Muscat": "31C sunny", "Salalah": "24C cloudy"}
  for name in data.keys() {
    if has(city, name) { return data[name] }
  }
  return "no data for " + city
}

let helper = agent("Noor", "You are a friendly assistant. Answer in one short sentence.", tools=[weather])
say helper.ask("Check the weather in Muscat please")
say helper.ask("And what did I just ask you?")
`,
  "studio.kd": `# an agent writes ideas, K$ turns them into pictures and a slideshow
let writer = agent("Writer", "You write short visual prompts for an image AI. Reply with the prompt only.")

let scenes = []
for topic in ["a student coding at night", "a science club workshop", "a startup team celebrating"] {
  let prompt = writer.ask("A cinematic image prompt about: " + topic)
  say "✍️", prompt
  push(scenes, image(prompt, size="wide"))
}
slideshow(scenes, seconds=2)
`,
  "arabic.kd": `# K$ also understands Arabic keywords
خل الاسم = "المنذر"
اطبع "هلا " + الاسم

دالة ضعف(س) {
  ارجع س * 2
}

لكل رقم في [1, 2, 3] {
  اذا رقم == 2 {
    اطبع "اثنين!"
  } والا {
    اطبع ضعف(رقم)
  }
}
`,
};
