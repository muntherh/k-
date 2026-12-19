"""K$ interpreter: walks the tree and runs it."""

import os
import sys

from .errors import KError, ReturnSignal, BreakSignal, ContinueSignal
from .parser import parse

sys.setrecursionlimit(10000)


class Env:
    def __init__(self, parent=None):
        self.vars = {}
        self.parent = parent

    def find(self, name):
        env = self
        while env is not None:
            if name in env.vars:
                return env
            env = env.parent
        return None

    def get(self, name, line=None):
        env = self.find(name)
        if env is None:
            raise KError(f"'{name}' is not defined (use: let {name} = ...)", line)
        return env.vars[name]

    def define(self, name, value):
        self.vars[name] = value

    def set(self, name, value, line=None):
        env = self.find(name)
        if env is None:
            # friendly: plain assignment creates the variable in the current scope
            self.vars[name] = value
        else:
            env.vars[name] = value


class KFunction:
    def __init__(self, name, params, body, closure, interp):
        self.name = name or "fn"
        self.params = params
        self.body = body
        self.closure = closure
        self.interp = interp
        self.doc = None
        if body and body[0].kind == "ExprStmt" and body[0].expr.kind == "Literal" and isinstance(body[0].expr.value, str):
            self.doc = body[0].expr.value

    def __call__(self, args, kwargs, line=None):
        return self.interp.call_function(self, args, kwargs, line)

    def __repr__(self):
        return f"<fn {self.name}({', '.join(p for p, _ in self.params)})>"


class Builtin:
    def __init__(self, name, fn, doc=""):
        self.name = name
        self.fn = fn
        self.doc = doc

    def __repr__(self):
        return f"<built-in {self.name}>"


def display(v):
    """How a value looks when printed with say."""
    if v is None:
        return "nil"
    if v is True:
        return "true"
    if v is False:
        return "false"
    if isinstance(v, float):
        if v.is_integer() and abs(v) < 1e15:
            return str(int(v))
        return repr(round(v, 10))
    if isinstance(v, str):
        return v
    if isinstance(v, list):
        return "[" + ", ".join(show(x) for x in v) + "]"
    if isinstance(v, dict):
        return "{" + ", ".join(f"{show(k)}: {show(x)}" for k, x in v.items()) + "}"
    return str(v)


def show(v):
    """Like display, but strings get quotes (used inside lists and in the terminal)."""
    if isinstance(v, str):
        return '"' + v.replace('"', '\\"') + '"'
    return display(v)


def type_name(v):
    if v is None:
        return "nil"
    if isinstance(v, bool):
        return "bool"
    if isinstance(v, (int, float)):
        return "number"
    if isinstance(v, str):
        return "text"
    if isinstance(v, list):
        return "list"
    if isinstance(v, dict):
        return "dict"
    if isinstance(v, (KFunction, Builtin)):
        return "function"
    return getattr(v, "k_type", type(v).__name__)


def truthy(v):
    if v is None or v is False:
        return False
    if isinstance(v, (int, float)) and not isinstance(v, bool):
        return v != 0
    if isinstance(v, (str, list, dict)):
        return len(v) > 0
    return True


class Interpreter:
    def __init__(self, out=None):
        self.globals = Env()
        self.out = out or sys.stdout
        self.script_dir = os.getcwd()
        self.used = set()
        from . import stdlib, media, agents
        for mod in (stdlib, media, agents):
            for name, fn, doc in mod.builtins(self):
                self.globals.define(name, Builtin(name, fn, doc))

    # ---------- running ----------
    def run_source(self, src, env=None, echo=False):
        tree = parse(src)
        env = env or self.globals
        last = None
        for i, node in enumerate(tree):
            if node.kind == "ExprStmt":
                last = self.eval(node.expr, env)
                if echo and last is not None and not isinstance(last, (KFunction, Builtin)):
                    self.write(self.echo_format(last))
            else:
                self.exec(node, env)
                last = None
        return last

    def run_file(self, path):
        path = os.path.abspath(path)
        with open(path, encoding="utf-8") as f:
            src = f.read()
        old = self.script_dir
        self.script_dir = os.path.dirname(path)
        try:
            return self.run_source(src)
        finally:
            self.script_dir = old

    def write(self, text):
        self.out.write(text + "\n")
        self.out.flush()

    def echo_format(self, v):
        return show(v)

    # ---------- statements ----------
    def exec_block(self, body, env):
        for node in body:
            self.exec(node, env)

    def exec(self, node, env):
        k = node.kind
        if k == "ExprStmt":
            self.eval(node.expr, env)
        elif k == "Let":
            env.define(node.name, self.eval(node.value, env))
        elif k == "Assign":
            self.assign(node, env)
        elif k == "Say":
            self.write(" ".join(display(self.eval(v, env)) for v in node.values))
        elif k == "FnDef":
            env.define(node.name, KFunction(node.name, node.params, node.body, env, self))
        elif k == "If":
            if truthy(self.eval(node.cond, env)):
                self.exec_block(node.body, Env(env))
            elif node.orelse:
                self.exec_block(node.orelse, Env(env))
        elif k == "While":
            guard = 0
            while truthy(self.eval(node.cond, env)):
                try:
                    self.exec_block(node.body, Env(env))
                except BreakSignal:
                    break
                except ContinueSignal:
                    continue
                guard += 1
        elif k == "For":
            it = self.eval(node.iterable, env)
            if isinstance(it, dict):
                seq = list(it.items()) if node.var2 else list(it.keys())
            elif isinstance(it, (list, str)):
                seq = list(enumerate(it)) if node.var2 else list(it)
            elif isinstance(it, range):
                seq = list(it)
            else:
                raise KError(f"Can't loop over a {type_name(it)}", node.line)
            for item in seq:
                scope = Env(env)
                if node.var2:
                    scope.define(node.var, item[0])
                    scope.define(node.var2, item[1])
                else:
                    scope.define(node.var, item)
                try:
                    self.exec_block(node.body, scope)
                except BreakSignal:
                    break
                except ContinueSignal:
                    continue
        elif k == "Return":
            raise ReturnSignal(None if node.value is None else self.eval(node.value, env))
        elif k == "Break":
            raise BreakSignal()
        elif k == "Continue":
            raise ContinueSignal()
        elif k == "Use":
            path = node.path
            if not os.path.isabs(path):
                path = os.path.join(self.script_dir, path)
            if not os.path.exists(path) and os.path.exists(path + ".kd"):
                path += ".kd"
            if not os.path.exists(path):
                raise KError(f"File not found: {node.path}", node.line)
            path = os.path.abspath(path)
            if path not in self.used:
                self.used.add(path)
                self.run_file(path)
        else:
            raise KError(f"Unknown statement {k}", node.line)

    def assign(self, node, env):
        value = self.eval(node.value, env)
        t = node.target
        if node.op != "=":
            current = self.eval(t, env)
            value = self.binary(node.op[0], current, value, node.line)
        if t.kind == "Name":
            env.set(t.name, value, node.line)
        elif t.kind == "Index":
            obj = self.eval(t.obj, env)
            idx = self.eval(t.index, env)
            try:
                if isinstance(obj, list):
                    obj[int(idx)] = value
                elif isinstance(obj, dict):
                    obj[idx] = value
                else:
                    raise KError(f"Can't set items on a {type_name(obj)}", node.line)
            except IndexError:
                raise KError(f"Index {display(idx)} is outside the list (size {len(obj)})", node.line)
        elif t.kind == "Member":
            obj = self.eval(t.obj, env)
            if isinstance(obj, dict):
                obj[t.name] = value
            else:
                raise KError(f"Can't set .{t.name} on a {type_name(obj)}", node.line)

    # ---------- expressions ----------
    def eval(self, node, env):
        k = node.kind
        if k == "Literal":
            return node.value
        if k == "Name":
            return env.get(node.name, node.line)
        if k == "Interp":
            return "".join(display(self.eval(p, env)) for p in node.parts)
        if k == "Binary":
            if node.op == "in":
                left = self.eval(node.left, env)
                right = self.eval(node.right, env)
                try:
                    return left in right
                except TypeError:
                    raise KError(f"Can't look inside a {type_name(right)}", node.line)
            return self.binary(node.op, self.eval(node.left, env), self.eval(node.right, env), node.line)
        if k == "Logic":
            left = self.eval(node.left, env)
            if node.op == "and":
                return self.eval(node.right, env) if truthy(left) else left
            return left if truthy(left) else self.eval(node.right, env)
        if k == "Unary":
            v = self.eval(node.operand, env)
            if node.op == "not":
                return not truthy(v)
            if not isinstance(v, (int, float)) or isinstance(v, bool):
                raise KError(f"Can't make a {type_name(v)} negative", node.line)
            return -v
        if k == "ListLit":
            return [self.eval(x, env) for x in node.items]
        if k == "DictLit":
            return {self.eval(a, env): self.eval(b, env) for a, b in node.pairs}
        if k == "Index":
            return self.index(self.eval(node.obj, env), self.eval(node.index, env), node.line)
        if k == "Member":
            return self.member(self.eval(node.obj, env), node.name, node.line)
        if k == "Call":
            func = self.eval(node.func, env)
            args = [self.eval(a, env) for a in node.args]
            kwargs = {n: self.eval(v, env) for n, v in node.kwargs}
            return self.call(func, args, kwargs, node.line)
        if k == "Pipe":
            value = self.eval(node.left, env)
            r = node.right
            if r.kind == "Call":
                func = self.eval(r.func, env)
                args = [value] + [self.eval(a, env) for a in r.args]
                kwargs = {n: self.eval(v, env) for n, v in r.kwargs}
                return self.call(func, args, kwargs, node.line)
            return self.call(self.eval(r, env), [value], {}, node.line)
        if k == "Lambda":
            return KFunction(None, node.params, node.body, env, self)
        raise KError(f"Unknown expression {k}", node.line)

    def binary(self, op, a, b, line):
        try:
            if op == "+":
                if isinstance(a, str) or isinstance(b, str):
                    return display(a) + display(b)
                if isinstance(a, list) and isinstance(b, list):
                    return a + b
                if isinstance(a, dict) and isinstance(b, dict):
                    return {**a, **b}
                self.need_numbers(op, a, b, line)
                return a + b
            if op == "-":
                self.need_numbers(op, a, b, line)
                return a - b
            if op == "*":
                if isinstance(a, (str, list)) and isinstance(b, int) and not isinstance(b, bool):
                    return a * b
                self.need_numbers(op, a, b, line)
                return a * b
            if op == "/":
                self.need_numbers(op, a, b, line)
                if b == 0:
                    raise KError("Can't divide by zero", line)
                r = a / b
                return int(r) if isinstance(a, int) and isinstance(b, int) and r.is_integer() else r
            if op == "%":
                self.need_numbers(op, a, b, line)
                if b == 0:
                    raise KError("Can't divide by zero", line)
                return a % b
            if op == "**":
                self.need_numbers(op, a, b, line)
                return a ** b
            if op == "==":
                return a == b
            if op == "!=":
                return a != b
            if op == "<":
                return a < b
            if op == ">":
                return a > b
            if op == "<=":
                return a <= b
            if op == ">=":
                return a >= b
        except TypeError:
            raise KError(f"Can't use '{op}' between a {type_name(a)} and a {type_name(b)}", line)
        raise KError(f"Unknown operator {op}", line)

    def need_numbers(self, op, a, b, line):
        for v in (a, b):
            if not isinstance(v, (int, float)) or isinstance(v, bool):
                raise KError(f"'{op}' needs numbers, got a {type_name(a)} and a {type_name(b)}", line)

    def index(self, obj, idx, line):
        try:
            if isinstance(obj, (list, str)):
                if not isinstance(idx, (int, float)):
                    raise KError("List positions must be numbers", line)
                return obj[int(idx)]
            if isinstance(obj, dict):
                if idx not in obj:
                    raise KError(f"Key {show(idx)} not found", line)
                return obj[idx]
        except IndexError:
            raise KError(f"Position {display(idx)} is outside (size {len(obj)})", line)
        raise KError(f"Can't use [ ] on a {type_name(obj)}", line)

    def member(self, obj, name, line):
        if isinstance(obj, dict) and name in obj:
            return obj[name]
        from .stdlib import method_for
        m = method_for(self, obj, name)
        if m is not None:
            return m
        getter = getattr(obj, "k_member", None)
        if getter is not None:
            v = getter(self, name)
            if v is not None:
                return v
        if isinstance(obj, dict):
            raise KError(f"Key '{name}' not found", line)
        raise KError(f"A {type_name(obj)} has no '.{name}'", line)

    def call(self, func, args, kwargs, line):
        if isinstance(func, KFunction):
            return self.call_function(func, args, kwargs, line)
        if isinstance(func, Builtin):
            try:
                return func.fn(args, kwargs, line)
            except KError as e:
                if e.line is None:
                    e.line = line
                raise
            except TypeError as e:
                raise KError(f"{func.name}(): wrong arguments ({e})", line)
        raise KError(f"A {type_name(func)} can't be called like a function", line)

    def call_function(self, f, args, kwargs, line):
        if len(args) > len(f.params):
            raise KError(f"{f.name}() takes {len(f.params)} values but got {len(args)}", line)
        scope = Env(f.closure)
        for i, (pname, default) in enumerate(f.params):
            if i < len(args):
                scope.define(pname, args[i])
            elif pname in kwargs:
                scope.define(pname, kwargs.pop(pname))
            elif default is not None:
                scope.define(pname, self.eval(default, f.closure))
            else:
                raise KError(f"{f.name}() is missing '{pname}'", line)
        if kwargs:
            raise KError(f"{f.name}() has no option '{next(iter(kwargs))}'", line)
        body = f.body
        try:
            for j, node in enumerate(body):
                if j == len(body) - 1 and node.kind == "ExprStmt":
                    return self.eval(node.expr, scope)  # last expression is returned
                self.exec(node, scope)
        except ReturnSignal as r:
            return r.value
        except (BreakSignal, ContinueSignal):
            raise KError("break/continue used outside a loop", line)
        return None
