"""Excel 公式词法分析器。

支持：
- 单元格引用（含 $ 绝对符号）：AI14, $BC$42
- 区域引用：BC42:BH43
- 数字（整数/小数）：0.8584, 1000
- 字符串："高密度"（单引号也可）
- 标识符/函数名：IF, HLOOKUP, FALSE, TRUE
- 运算符：+ - * / ^ ( ) , : = < > <= >= <>
"""
from __future__ import annotations
from dataclasses import dataclass
from enum import Enum, auto


class TokenType(Enum):
    NUMBER = auto()
    STRING = auto()
    CELL = auto()        # 单元格引用，如 AI14 / $BC$42
    RANGE = auto()       # 区域引用，如 BC42:BH43
    IDENT = auto()       # 函数名 / TRUE / FALSE
    OP = auto()          # 运算符 + - * / ^ = < > <= >= <>
    LPAREN = auto()
    RPAREN = auto()
    COMMA = auto()
    COLON = auto()
    EOF = auto()


@dataclass
class Token:
    type: TokenType
    value: str
    pos: int = 0

    def __repr__(self):
        return f"Token({self.type.name}, {self.value!r})"


# 单元格引用正则：列字母(1-3位) + 行数字，可有 $
_CELL_PART = r"\$?[A-Za-z]{1,3}\$?\d+"


def _is_cell(s: str) -> bool:
    import re
    return re.fullmatch(_CELL_PART, s) is not None


def tokenize(formula: str) -> list[Token]:
    """把公式字符串切成 token 列表。公式可带前缀 =。"""
    import re
    s = formula.strip()
    if s.startswith("="):
        s = s[1:]
    # Excel 365 隐式交集运算符 @（如 @IFERROR(...)）：仅剥离字符串外的 @
    if "@" in s:
        buf, quote = [], None
        for ch in s:
            if quote:
                buf.append(ch)
                if ch == quote:
                    quote = None
            elif ch in ('"', "'"):
                quote = ch
                buf.append(ch)
            elif ch != "@":
                buf.append(ch)
        s = "".join(buf)
    tokens: list[Token] = []
    i = 0
    n = len(s)
    while i < n:
        ch = s[i]
        # 空白
        if ch.isspace():
            i += 1
            continue
        # 字符串
        if ch in ('"', "'"):
            quote = ch
            i += 1
            start = i
            buf = []
            while i < n:
                if s[i] == quote:
                    # Excel 里 "" 表示转义引号
                    if i + 1 < n and s[i + 1] == quote:
                        buf.append(quote)
                        i += 2
                        continue
                    break
                buf.append(s[i])
                i += 1
            if i >= n:
                raise ValueError(f"字符串未闭合: {formula!r}")
            i += 1
            tokens.append(Token(TokenType.STRING, "".join(buf), start))
            continue
        # 数字（含 .5 这种）
        if ch.isdigit() or (ch == "." and i + 1 < n and s[i + 1].isdigit()):
            m = re.match(r"\d+(?:\.\d+)?|\.\d+", s[i:])
            assert m
            tokens.append(Token(TokenType.NUMBER, m.group(), i))
            i += len(m.group())
            continue
        # 单元格 / 区域 / 标识符（字母开头或 $）
        if ch.isalpha() or ch == "$":
            m = re.match(r"\$?[A-Za-z]{1,3}\$?\d+|[A-Za-z_][A-Za-z0-9_.]*", s[i:])
            assert m
            word = m.group()
            i += len(m.group())
            # 区域：CELL:CELL 或 IDENT:IDENT（如 BC42:BH43）
            if i < n and s[i] == ":":
                m2 = re.match(r":(\$?[A-Za-z]{1,3}\$?\d+)", s[i:])
                if m2:
                    tokens.append(Token(TokenType.RANGE, word + m2.group(), i - len(word)))
                    i += len(m2.group())
                    continue
            if _is_cell(word):
                tokens.append(Token(TokenType.CELL, word.replace("$", "").upper(), i - len(word)))
            else:
                tokens.append(Token(TokenType.IDENT, word.upper(), i - len(word)))
            continue
        # 双字符运算符
        if s[i:i + 2] in ("<=", ">=", "<>"):
            tokens.append(Token(TokenType.OP, s[i:i + 2], i))
            i += 2
            continue
        # 单字符
        if ch in "+-*/^=<>":
            tokens.append(Token(TokenType.OP, ch, i))
            i += 1
            continue
        if ch == "(":
            tokens.append(Token(TokenType.LPAREN, ch, i)); i += 1; continue
        if ch == ")":
            tokens.append(Token(TokenType.RPAREN, ch, i)); i += 1; continue
        if ch == ",":
            tokens.append(Token(TokenType.COMMA, ch, i)); i += 1; continue
        if ch == ":":
            tokens.append(Token(TokenType.COLON, ch, i)); i += 1; continue
        if ch == "%":  # 百分号：跟在数字后，转成 /100 由 parser 处理；这里简单跳过并记录
            tokens.append(Token(TokenType.OP, "%", i)); i += 1; continue
        raise ValueError(f"无法识别的字符 {ch!r} 位置 {i} 于公式 {formula!r}")
    tokens.append(Token(TokenType.EOF, "", n))
    return tokens
