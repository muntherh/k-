"""K$ parser: turns tokens into a tree the interpreter can walk."""

from .errors import KError
from .lexer import tokenize


class Node:
    def __init__(self, kind, line, **fields):
        self.kind = kind
        self.line = line
        self.__dict__.update(fields)

    def __repr__(self):
        items = ", ".join(f"{k}={v!r}" for k, v in self.__dict__.items() if k not in ("kind", "line"))
        return f"{self.kind}({items})"


ASSIGN_OPS = ("=", "+=", "-=", "*=", "/=")
COMPARE_OPS = ("==", "!=", "<", ">", "<=", ">=")


class Parser:
    def __init__(self, tokens):
        self.toks = tokens
        self.pos = 0

    # ---------- helpers ----------
    @property
    def tok(self):
        return self.toks[self.pos]

    def peek(self, k=1):
        return self.toks[min(self.pos + k, len(self.toks) - 1)]

    def advance(self):
        t = self.toks[self.pos]
        self.pos += 1
        return t

    def at(self, kind, value=None):
        t = self.tok
        return t.kind == kind and (value is None or t.value == value)

    def at_op(self, *values):
        return self.tok.kind == "OP" and self.tok.value in values

    def at_kw(self, *values):
        return self.tok.kind == "KW" and self.tok.value in values

    def expect(self, kind, value=None, what=None):
        if not self.at(kind, value):
            got = self.tok.value if self.tok.kind != "EOF" else "end of code"
            if got == "\n":
                got = "end of line"
            want = what or (value if value is not None else kind)
            raise KError(f"Expected {want} but found {got!r}", self.tok.line)
        return self.advance()

    def skip_newlines(self):
        while self.at("NL") or self.at_op(";"):
            self.advance()

    # ---------- statements ----------
    def parse_program(self):
        body = []
        self.skip_newlines()
        while not self.at("EOF"):
            body.append(self.statement())
            self.skip_newlines()
        return body

    def block(self):
        self.skip_newlines_before_brace()
        self.expect("OP", "{", "'{' to start a block")
        body = []
        self.skip_newlines()
        while not self.at_op("}"):
            if self.at("EOF"):
                raise KError("Block never closed: missing '}'", self.tok.line)
            body.append(self.statement())
            self.skip_newlines()
        self.advance()
        return body

    def skip_newlines_before_brace(self):
        # allow the '{' of a block to sit on the next line
        save = self.pos
        self.skip_newlines()
        if not self.at_op("{"):
            self.pos = save

    def statement(self):
        t = self.tok
        line = t.line
        if t.kind == "KW":
            kw = t.value
            if kw == "let":
                self.advance()
                name = self.expect("ID", what="a variable name").value
                self.expect("OP", "=", "'='")
                return Node("Let", line, name=name, value=self.expression())
            if kw == "fn" and self.peek().kind == "ID":
                self.advance()
                name = self.advance().value
                params = self.params()
                body = self.block()
                return Node("FnDef", line, name=name, params=params, body=body)
            if kw == "if":
                return self.if_statement()
            if kw == "while":
                self.advance()
                cond = self.expression()
                return Node("While", line, cond=cond, body=self.block())
            if kw == "for":
                self.advance()
                var = self.expect("ID", what="a loop variable").value
                var2 = None
                if self.at_op(","):
                    self.advance()
                    var2 = self.expect("ID", what="a second loop variable").value
                self.expect("KW", "in", "'in'")
                it = self.expression()
                return Node("For", line, var=var, var2=var2, iterable=it, body=self.block())
            if kw == "return":
                self.advance()
                value = None
                if not (self.at("NL") or self.at_op("}", ";") or self.at("EOF")):
                    value = self.expression()
                return Node("Return", line, value=value)
            if kw == "break":
                self.advance()
                return Node("Break", line)
            if kw == "continue":
                self.advance()
                return Node("Continue", line)
            if kw == "say":
                self.advance()
                values = []
                if not (self.at("NL") or self.at_op("}", ";") or self.at("EOF")):
                    values.append(self.expression())
                    while self.at_op(","):
                        self.advance()
                        values.append(self.expression())
                return Node("Say", line, values=values)
            if kw == "use":
                self.advance()
                path = self.expect("STR", what="a file name in quotes").value
                return Node("Use", line, path=path)

        expr = self.expression()
        if self.at_op(*ASSIGN_OPS):
            op = self.advance().value
            if expr.kind not in ("Name", "Index", "Member"):
                raise KError("You can only assign to a variable, an item or a field", line)
            value = self.expression()
            return Node("Assign", line, target=expr, op=op, value=value)
        return Node("ExprStmt", line, expr=expr)

    def if_statement(self):
        line = self.tok.line
        self.advance()  # if / elif
        cond = self.expression()
        body = self.block()
        orelse = None
        save = self.pos
        self.skip_newlines()
        if self.at_kw("elif"):
            orelse = [self.if_statement()]
        elif self.at_kw("else"):
            self.advance()
            if self.at_kw("if"):
                orelse = [self.if_statement()]
            else:
                orelse = self.block()
        else:
            self.pos = save
        return Node("If", line, cond=cond, body=body, orelse=orelse)

    def params(self):
        self.expect("OP", "(", "'('")
        params = []  # list of (name, default_node_or_None)
        while not self.at_op(")"):
            name = self.expect("ID", what="a parameter name").value
            default = None
            if self.at_op("="):
                self.advance()
                default = self.expression()
            params.append((name, default))
            if not self.at_op(")"):
                self.expect("OP", ",", "',' or ')'")
        self.advance()
        return params

    # ---------- expressions ----------
    def expression(self):
        return self.pipe()

    def pipe(self):
        left = self.or_expr()
        while self.at_op("->"):
            line = self.advance().line
            right = self.or_expr()
            left = Node("Pipe", line, left=left, right=right)
        return left

    def or_expr(self):
        left = self.and_expr()
        while self.at_kw("or"):
            line = self.advance().line
            left = Node("Logic", line, op="or", left=left, right=self.and_expr())
        return left

    def and_expr(self):
        left = self.not_expr()
        while self.at_kw("and"):
            line = self.advance().line
            left = Node("Logic", line, op="and", left=left, right=self.not_expr())
        return left

    def not_expr(self):
        if self.at_kw("not"):
            line = self.advance().line
            return Node("Unary", line, op="not", operand=self.not_expr())
        return self.comparison()

    def comparison(self):
        left = self.additive()
        while self.at_op(*COMPARE_OPS) or self.at_kw("in"):
            t = self.advance()
            op = t.value
            left = Node("Binary", t.line, op=op, left=left, right=self.additive())
        return left

    def additive(self):
        left = self.term()
        while self.at_op("+", "-"):
            t = self.advance()
            left = Node("Binary", t.line, op=t.value, left=left, right=self.term())
        return left

    def term(self):
        left = self.unary()
        while self.at_op("*", "/", "%"):
            t = self.advance()
            left = Node("Binary", t.line, op=t.value, left=left, right=self.unary())
        return left

    def unary(self):
        if self.at_op("-"):
            line = self.advance().line
            return Node("Unary", line, op="-", operand=self.unary())
        return self.power()

    def power(self):
        base = self.postfix()
        if self.at_op("**"):
            line = self.advance().line
            return Node("Binary", line, op="**", left=base, right=self.unary())
        return base

    def postfix(self):
        node = self.primary()
        while True:
            if self.at_op("("):
                line = self.tok.line
                args, kwargs = self.call_args()
                node = Node("Call", line, func=node, args=args, kwargs=kwargs)
            elif self.at_op("["):
                line = self.advance().line
                index = self.expression()
                self.expect("OP", "]", "']'")
                node = Node("Index", line, obj=node, index=index)
            elif self.at_op("."):
                line = self.advance().line
                name = self.advance()
                if name.kind not in ("ID", "KW"):
                    raise KError("Expected a name after '.'", line)
                node = Node("Member", line, obj=node, name=name.value)
            else:
                return node

    def call_args(self):
        self.expect("OP", "(")
        args, kwargs = [], []
        while not self.at_op(")"):
            if self.at("ID") and self.peek().kind == "OP" and self.peek().value == "=":
                name = self.advance().value
                self.advance()
                kwargs.append((name, self.expression()))
            else:
                if kwargs:
                    raise KError("Put plain values before named ones like size=...", self.tok.line)
                args.append(self.expression())
            if not self.at_op(")"):
                self.expect("OP", ",", "',' or ')'")
        self.advance()
        return args, kwargs

    def primary(self):
        t = self.tok
        line = t.line
        if t.kind == "NUM":
            self.advance()
            return Node("Literal", line, value=t.value)
        if t.kind == "STR":
            self.advance()
            return self.string_node(t.value, line)
        if t.kind == "KW":
            if t.value in ("true", "false", "nil"):
                self.advance()
                return Node("Literal", line, value={"true": True, "false": False, "nil": None}[t.value])
            if t.value == "fn":
                self.advance()
                params = self.params()
                body = self.block()
                return Node("Lambda", line, params=params, body=body)
        if t.kind == "ID":
            self.advance()
            return Node("Name", line, name=t.value)
        if self.at_op("("):
            self.advance()
            expr = self.expression()
            self.expect("OP", ")", "')'")
            return expr
        if self.at_op("["):
            self.advance()
            items = []
            self.skip_newlines()
            while not self.at_op("]"):
                items.append(self.expression())
                self.skip_newlines()
                if not self.at_op("]"):
                    self.expect("OP", ",", "',' or ']'")
                    self.skip_newlines()
            self.advance()
            return Node("ListLit", line, items=items)
        if self.at_op("{"):
            self.advance()
            pairs = []
            self.skip_newlines()
            while not self.at_op("}"):
                kt = self.tok
                if kt.kind in ("ID", "KW") and self.peek().kind == "OP" and self.peek().value == ":":
                    self.advance()
                    key = Node("Literal", kt.line, value=kt.value)
                else:
                    key = self.expression()
                self.expect("OP", ":", "':'")
                self.skip_newlines()
                pairs.append((key, self.expression()))
                self.skip_newlines()
                if not self.at_op("}"):
                    self.expect("OP", ",", "',' or '}'")
                    self.skip_newlines()
            self.advance()
            return Node("DictLit", line, pairs=pairs)
        got = t.value if t.kind != "EOF" else "end of code"
        if got == "\n":
            got = "end of line"
        raise KError(f"Did not expect {got!r} here", line)

    def string_node(self, text, line):
        """Strings support ${expression} inside them."""
        if "${" not in text:
            return Node("Literal", line, value=text.replace("\\$", "$"))
        parts = []
        i, buf = 0, []
        while i < len(text):
            if text.startswith("\\$", i):
                buf.append("$")
                i += 2
                continue
            if text.startswith("${", i):
                depth, j = 1, i + 2
                while j < len(text) and depth:
                    if text[j] == "{":
                        depth += 1
                    elif text[j] == "}":
                        depth -= 1
                    j += 1
                if depth:
                    raise KError("'${' in a string was never closed with '}'", line)
                if buf:
                    parts.append(Node("Literal", line, value="".join(buf)))
                    buf = []
                inner = text[i + 2:j - 1]
                sub = Parser(tokenize(inner))
                sub.skip_newlines()
                expr = sub.expression()
                for tk in sub.toks:
                    tk.line = line
                parts.append(expr)
                i = j
                continue
            buf.append(text[i])
            i += 1
        if buf:
            parts.append(Node("Literal", line, value="".join(buf)))
        return Node("Interp", line, parts=parts)


def parse(src):
    return Parser(tokenize(src)).parse_program()
