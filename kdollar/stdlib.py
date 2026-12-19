"""K$ standard library: everyday built-in functions and methods."""

import json
import math
import os
import random as _random
import time
import datetime

from .errors import KError


def _num(v, what="value"):
    if isinstance(v, bool) or not isinstance(v, (int, float)):
        raise KError(f"{what} must be a number")
    return v


def builtins(interp):
    from .interp import display, type_name, truthy, KFunction, Builtin

    def call(f, *args):
        return interp.call(f, list(args), {}, None)

    def b_print(args, kw, line):
        interp.write(" ".join(display(a) for a in args))

    def b_len(args, kw, line):
        try:
            return len(args[0])
        except TypeError:
            raise KError(f"len() doesn't work on a {type_name(args[0])}")

    def b_str(args, kw, line):
        return display(args[0])

    def b_num(args, kw, line):
        v = args[0]
        if isinstance(v, (int, float)) and not isinstance(v, bool):
            return v
        try:
            s = str(v).strip()
            return int(s) if s.lstrip("-").isdigit() else float(s)
        except ValueError:
            raise KError(f"Can't turn {display(v)!r} into a number")

    def b_int(args, kw, line):
        return int(b_num(args, kw, line))

    def b_round(args, kw, line):
        digits = int(args[1]) if len(args) > 1 else 0
        r = round(_num(args[0]), digits)
        return int(r) if digits == 0 else r

    def b_range(args, kw, line):
        nums = [int(_num(a)) for a in args]
        return list(range(*nums))

    def b_type(args, kw, line):
        return type_name(args[0])

    def b_ask(args, kw, line):
        prompt = display(args[0]) if args else ""
        try:
            return input(prompt)
        except EOFError:
            return ""

    def b_push(args, kw, line):
        args[0].append(args[1])
        return args[0]

    def b_pop(args, kw, line):
        lst = args[0]
        if not lst:
            raise KError("pop() on an empty list")
        return lst.pop(int(args[1])) if len(args) > 1 else lst.pop()

    def b_keys(args, kw, line):
        return list(args[0].keys())

    def b_values(args, kw, line):
        return list(args[0].values())

    def b_join(args, kw, line):
        sep = args[1] if len(args) > 1 else ""
        return sep.join(display(x) for x in args[0])

    def b_split(args, kw, line):
        sep = args[1] if len(args) > 1 else None
        return args[0].split(sep)

    def b_upper(args, kw, line):
        return args[0].upper()

    def b_lower(args, kw, line):
        return args[0].lower()

    def b_trim(args, kw, line):
        return args[0].strip()

    def b_replace(args, kw, line):
        return args[0].replace(args[1], args[2])

    def b_has(args, kw, line):
        return args[1] in args[0]

    def b_read(args, kw, line):
        path = _path(interp, args[0])
        if not os.path.exists(path):
            raise KError(f"File not found: {args[0]}")
        with open(path, encoding="utf-8") as f:
            return f.read()

    def b_write(args, kw, line):
        path = _path(interp, args[0])
        os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
        with open(path, "w", encoding="utf-8") as f:
            f.write(display(args[1]))
        return args[0]

    def b_append(args, kw, line):
        path = _path(interp, args[0])
        with open(path, "a", encoding="utf-8") as f:
            f.write(display(args[1]))
        return args[0]

    def b_exists(args, kw, line):
        return os.path.exists(_path(interp, args[0]))

    def b_files(args, kw, line):
        folder = _path(interp, args[0] if args else ".")
        return sorted(os.listdir(folder))

    def b_time(args, kw, line):
        return time.time()

    def b_now(args, kw, line):
        fmt = args[0] if args else "%Y-%m-%d %H:%M"
        return datetime.datetime.now().strftime(fmt)

    def b_sleep(args, kw, line):
        time.sleep(_num(args[0]))

    def b_random(args, kw, line):
        if len(args) == 2:
            return _random.randint(int(args[0]), int(args[1]))
        return _random.random()

    def b_choice(args, kw, line):
        if not args[0]:
            raise KError("choice() needs a list with something in it")
        return _random.choice(args[0])

    def b_map(args, kw, line):
        return [call(args[1], x) for x in args[0]]

    def b_filter(args, kw, line):
        return [x for x in args[0] if truthy(call(args[1], x))]

    def b_sort(args, kw, line):
        lst = list(args[0])
        if len(args) > 1:
            return sorted(lst, key=lambda x: call(args[1], x))
        try:
            return sorted(lst)
        except TypeError:
            raise KError("sort() can't compare these values")

    def b_reverse(args, kw, line):
        v = args[0]
        return v[::-1]

    def b_sum(args, kw, line):
        return sum(args[0])

    def b_min(args, kw, line):
        return min(args[0]) if len(args) == 1 else min(args)

    def b_max(args, kw, line):
        return max(args[0]) if len(args) == 1 else max(args)

    def b_abs(args, kw, line):
        return abs(_num(args[0]))

    def b_sqrt(args, kw, line):
        return math.sqrt(_num(args[0]))

    def b_to_json(args, kw, line):
        return json.dumps(args[0], ensure_ascii=False, indent=2 if kw.get("pretty") else None, default=str)

    def b_from_json(args, kw, line):
        try:
            return json.loads(args[0])
        except ValueError as e:
            raise KError(f"Not valid JSON: {e}")

    def b_env(args, kw, line):
        return os.environ.get(args[0], args[1] if len(args) > 1 else None)

    def b_error(args, kw, line):
        raise KError(display(args[0]) if args else "error")

    def b_help(args, kw, line):
        if args:
            f = args[0]
            doc = getattr(f, "doc", None)
            interp.write(doc or f"No help written for {display(f)}")
            return None
        names = sorted(n for n, v in interp.globals.vars.items() if isinstance(v, Builtin))
        interp.write("Built-in functions: " + ", ".join(names))
        interp.write("Try: help(image)")

    return [
        ("print", b_print, "print(a, b, ...) - same as say"),
        ("len", b_len, "len(x) - size of a text, list or dict"),
        ("str", b_str, "str(x) - turn anything into text"),
        ("num", b_num, "num(x) - turn text into a number"),
        ("int", b_int, "int(x) - whole number"),
        ("round", b_round, "round(x, digits=0)"),
        ("range", b_range, "range(end) / range(start, end) / range(start, end, step)"),
        ("type", b_type, "type(x) - 'number', 'text', 'list', 'dict', 'bool', 'nil', 'function'..."),
        ("input", b_ask, "input(question) - read a line typed by the user"),
        ("push", b_push, "push(list, value) - add to the end"),
        ("pop", b_pop, "pop(list) - remove the last item"),
        ("keys", b_keys, "keys(dict)"),
        ("values", b_values, "values(dict)"),
        ("join", b_join, "join(list, sep='')"),
        ("split", b_split, "split(text, sep)"),
        ("upper", b_upper, "upper(text)"),
        ("lower", b_lower, "lower(text)"),
        ("trim", b_trim, "trim(text) - remove spaces at both ends"),
        ("replace", b_replace, "replace(text, old, new)"),
        ("has", b_has, "has(container, value)"),
        ("read", b_read, "read(path) - read a text file"),
        ("write", b_write, "write(path, text) - save a text file"),
        ("append", b_append, "append(path, text) - add to the end of a file"),
        ("exists", b_exists, "exists(path)"),
        ("files", b_files, "files(folder='.') - list a folder"),
        ("time", b_time, "time() - seconds since 1970"),
        ("now", b_now, "now(format='%Y-%m-%d %H:%M')"),
        ("sleep", b_sleep, "sleep(seconds)"),
        ("random", b_random, "random() / random(min, max)"),
        ("choice", b_choice, "choice(list) - a random item"),
        ("map", b_map, "map(list, fn)"),
        ("filter", b_filter, "filter(list, fn)"),
        ("sort", b_sort, "sort(list, key_fn?)"),
        ("reverse", b_reverse, "reverse(list_or_text)"),
        ("sum", b_sum, "sum(list)"),
        ("min", b_min, "min(list)"),
        ("max", b_max, "max(list)"),
        ("abs", b_abs, "abs(x)"),
        ("sqrt", b_sqrt, "sqrt(x)"),
        ("to_json", b_to_json, "to_json(value, pretty=true)"),
        ("from_json", b_from_json, "from_json(text)"),
        ("env", b_env, "env(name, default) - read an environment variable"),
        ("error", b_error, "error(message) - stop with an error"),
        ("help", b_help, "help() or help(function)"),
    ]


def _path(interp, p):
    p = str(p)
    if os.path.isabs(p):
        return p
    return os.path.join(os.getcwd(), p)


# ---------- methods: "text".upper(), list.push(x), dict.keys() ----------
_STR_METHODS = {
    "upper": lambda s: s.upper(),
    "lower": lambda s: s.lower(),
    "trim": lambda s: s.strip(),
    "split": lambda s, sep=None: s.split(sep),
    "replace": lambda s, a, b: s.replace(a, b),
    "has": lambda s, x: x in s,
    "starts": lambda s, x: s.startswith(x),
    "ends": lambda s, x: s.endswith(x),
    "find": lambda s, x: s.find(x),
}

_LIST_METHODS = {
    "push": lambda l, x: (l.append(x), l)[1],
    "pop": lambda l, i=None: l.pop() if i is None else l.pop(int(i)),
    "has": lambda l, x: x in l,
    "find": lambda l, x: l.index(x) if x in l else -1,
    "first": lambda l: l[0] if l else None,
    "last": lambda l: l[-1] if l else None,
}

_DICT_METHODS = {
    "keys": lambda d: list(d.keys()),
    "values": lambda d: list(d.values()),
    "has": lambda d, k: k in d,
    "get": lambda d, k, default=None: d.get(k, default),
    "remove": lambda d, k: d.pop(k, None),
}


def method_for(interp, obj, name):
    from .interp import Builtin, display

    if name == "len" and isinstance(obj, (str, list, dict)):
        return len(obj)
    table = None
    if isinstance(obj, str):
        table = _STR_METHODS
    elif isinstance(obj, list):
        table = dict(_LIST_METHODS)
        table["join"] = lambda l, sep="": sep.join(display(x) for x in l)
        table["map"] = lambda l, f: [interp.call(f, [x], {}, None) for x in l]
        table["filter"] = lambda l, f: [x for x in l if interp.call(f, [x], {}, None)]
    elif isinstance(obj, dict):
        table = _DICT_METHODS
    if table and name in table:
        fn = table[name]
        return Builtin(name, lambda args, kw, line: fn(obj, *args, **kw), f".{name}()")
    return None
