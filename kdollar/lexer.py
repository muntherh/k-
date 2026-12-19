"""K$ lexer: turns source text into tokens."""

from .errors import KError

# English keywords, plus Arabic aliases that map to the same keyword.
KEYWORDS = {
    "let", "fn", "return", "if", "elif", "else", "while", "for", "in",
    "break", "continue", "say", "true", "false", "nil", "and", "or", "not", "use",
}

ARABIC = {
    "خل": "let", "متغير": "let",
    "دالة": "fn",
    "ارجع": "return",
    "اذا": "if", "إذا": "if",
    "والا_اذا": "elif", "وإلا_إذا": "elif",
    "والا": "else", "وإلا": "else",
    "طالما": "while",
    "لكل": "for",
    "في": "in",
    "توقف": "break",
    "كمل": "continue",
    "اطبع": "say", "قول": "say",
    "صح": "true",
    "خطأ": "false", "غلط": "false",
    "لاشي": "nil",
    "و": "and",
    "او": "or", "أو": "or",
    "مو": "not", "ليس": "not",
    "استخدم": "use",
}

OPERATORS = [
    "**", "==", "!=", "<=", ">=", "+=", "-=", "*=", "/=", "->",
    "+", "-", "*", "/", "%", "<", ">", "=", "(", ")", "[", "]",
    "{", "}", ",", ".", ":", ";",
]


class Token:
    __slots__ = ("kind", "value", "line", "col")

    def __init__(self, kind, value, line, col):
        self.kind = kind      # NUM, STR, ID, KW, OP, NL, EOF
        self.value = value
        self.line = line
        self.col = col

    def __repr__(self):
        return f"Token({self.kind},{self.value!r},{self.line})"


def _is_ident_start(ch):
    return ch.isalpha() or ch == "_" or ch == "$"


def _is_ident_char(ch):
    return ch.isalnum() or ch == "_" or ch == "$"


def tokenize(src):
    tokens = []
    i, line, col = 0, 1, 1
    depth = 0  # depth inside () and [] -> newlines ignored there
    n = len(src)

    def add(kind, value, l, c):
        tokens.append(Token(kind, value, l, c))

    while i < n:
        ch = src[i]

        if ch == "#":
            while i < n and src[i] != "\n":
                i += 1
            continue

        if ch == "\n":
            if depth == 0:
                add("NL", "\n", line, col)
            i += 1
            line += 1
            col = 1
            continue

        if ch in " \t\r":
            i += 1
            col += 1
            continue

        start_line, start_col = line, col

        # numbers
        if ch.isdigit():
            j = i
            seen_dot = False
            while j < n and (src[j].isdigit() or (src[j] == "." and not seen_dot and j + 1 < n and src[j + 1].isdigit()) or src[j] == "_"):
                if src[j] == ".":
                    seen_dot = True
                j += 1
            text = src[i:j].replace("_", "")
            add("NUM", float(text) if seen_dot else int(text), start_line, start_col)
            col += j - i
            i = j
            continue

        # strings: "..." or '...' or triple-quoted """..."""
        if ch in "\"'":
            triple = src[i:i + 3] in ('"""', "'''")
            quote = src[i:i + 3] if triple else ch
            j = i + len(quote)
            buf = []
            while True:
                if j >= n:
                    raise KError("String never closed", start_line)
                if src.startswith(quote, j):
                    j += len(quote)
                    break
                c = src[j]
                if c == "\n":
                    if not triple:
                        raise KError("String never closed (use \"\"\" for multi-line text)", start_line)
                    line += 1
                if c == "\\" and j + 1 < n:
                    nxt = src[j + 1]
                    buf.append({"n": "\n", "t": "\t", "\\": "\\", '"': '"', "'": "'", "$": "\\$"}.get(nxt, "\\" + nxt))
                    j += 2
                    continue
                buf.append(c)
                j += 1
            add("STR", "".join(buf), start_line, start_col)
            col += j - i
            i = j
            continue

        # identifiers / keywords (Unicode letters allowed, so Arabic names work)
        if _is_ident_start(ch):
            j = i
            while j < n and _is_ident_char(src[j]):
                j += 1
            word = src[i:j]
            if word in KEYWORDS:
                add("KW", word, start_line, start_col)
            elif word in ARABIC:
                add("KW", ARABIC[word], start_line, start_col)
            else:
                add("ID", word, start_line, start_col)
            col += j - i
            i = j
            continue

        for op in OPERATORS:
            if src.startswith(op, i):
                if op in "([":
                    depth += 1
                elif op in ")]":
                    depth = max(0, depth - 1)
                add("OP", op, start_line, start_col)
                i += len(op)
                col += len(op)
                break
        else:
            raise KError(f"Unexpected character {ch!r}", line)

    add("NL", "\n", line, col)
    add("EOF", None, line, col)
    return tokens


def open_brackets(src):
    """How many brackets are still open (used by the terminal for multi-line input)."""
    try:
        toks = tokenize(src)
    except KError as e:
        if "never closed" in str(e) and '"""' in src:
            return 1
        return 0
    bal = 0
    for t in toks:
        if t.kind == "OP" and t.value in "([{":
            bal += 1
        elif t.kind == "OP" and t.value in ")]}":
            bal -= 1
    return bal
