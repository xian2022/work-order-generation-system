"""递归下降解析器：Token 流 → AST。

语法优先级（高→低）：
  比较  = <> < > <= >=
  加    + -
  乘    * /
  幂    ^（右结合）
  一元  -
  原子  数字 / 字符串 / 单元格 / 区域 / 函数 / (表达式)
"""
from __future__ import annotations
from .lexer import tokenize, Token, TokenType
from .ast_nodes import Node, Number, String, Bool, Cell, Range, Unary, Binary, Func, walk

_ALLOWED_FUNCS = {"IF", "HLOOKUP", "VLOOKUP", "TRUE", "FALSE", "ABS", "ROUND", "MAX", "MIN", "SUM"}


class ParseError(ValueError):
    pass


class Parser:
    def __init__(self, tokens: list[Token]):
        self.tokens = tokens
        self.i = 0

    def peek(self) -> Token:
        return self.tokens[self.i]

    def advance(self) -> Token:
        t = self.tokens[self.i]
        self.i += 1
        return t

    def expect(self, typ: TokenType, what: str = "") -> Token:
        t = self.peek()
        if t.type != typ:
            raise ParseError(f"期望 {what or typ.name}，实际 {t}（位置 {t.pos}）")
        return self.advance()

    def parse(self) -> Node:
        node = self.parse_compare()
        if self.peek().type != TokenType.EOF:
            raise ParseError(f"公式末尾有多余内容: {self.peek()}")
        return node

    # 比较运算（无结合性，这里按左结合处理足够）
    def parse_compare(self) -> Node:
        node = self.parse_add()
        while self.peek().type == TokenType.OP and self.peek().value in ("=", "<>", "<", ">", "<=", ">="):
            op = self.advance().value
            node = Binary(op, node, self.parse_add())
        return node

    def parse_add(self) -> Node:
        node = self.parse_mul()
        while self.peek().type == TokenType.OP and self.peek().value in ("+", "-"):
            op = self.advance().value
            node = Binary(op, node, self.parse_mul())
        return node

    def parse_mul(self) -> Node:
        node = self.parse_unary()
        while self.peek().type == TokenType.OP and self.peek().value in ("*", "/", "%"):
            op = self.advance().value
            if op == "%":
                node = Binary("/", node, Number(100))   # 百分号：x% = x/100
            else:
                node = Binary(op, node, self.parse_unary())
        return node

    def parse_unary(self) -> Node:
        if self.peek().type == TokenType.OP and self.peek().value == "-":
            self.advance()
            return Unary("-", self.parse_unary())
        if self.peek().type == TokenType.OP and self.peek().value == "+":
            self.advance()
            return self.parse_unary()
        return self.parse_power()

    def parse_power(self) -> Node:
        node = self.parse_atom()
        if self.peek().type == TokenType.OP and self.peek().value == "^":
            self.advance()
            node = Binary("^", node, self.parse_unary())  # ^ 右结合
        return node

    def parse_atom(self) -> Node:
        t = self.peek()
        # 数字
        if t.type == TokenType.NUMBER:
            self.advance()
            return Number(float(t.value))
        # 字符串
        if t.type == TokenType.STRING:
            self.advance()
            return String(t.value)
        # 区域
        if t.type == TokenType.RANGE:
            self.advance()
            a, b = t.value.split(":", 1)
            return Range(a, b)
        # 单元格
        if t.type == TokenType.CELL:
            self.advance()
            return Cell(t.value)
        # 括号
        if t.type == TokenType.LPAREN:
            self.advance()
            node = self.parse_compare()
            self.expect(TokenType.RPAREN, ")")
            return node
        # 函数 / TRUE / FALSE
        if t.type == TokenType.IDENT:
            self.advance()
            name = t.value
            if name in ("TRUE", "FALSE"):
                return Bool(name == "TRUE")
            if name not in _ALLOWED_FUNCS:
                raise ParseError(f"不允许的函数: {name}")
            self.expect(TokenType.LPAREN, "(")
            args: list[Node] = []
            if self.peek().type != TokenType.RPAREN:
                args.append(self.parse_compare())
                while self.peek().type == TokenType.COMMA:
                    self.advance()
                    args.append(self.parse_compare())
            self.expect(TokenType.RPAREN, ")")
            return Func(name, args)
        raise ParseError(f"无法解析的 token: {t}（位置 {t.pos}）")


def parse(formula: str) -> Node:
    """把一条 Excel 公式解析为 AST。"""
    return Parser(tokenize(formula)).parse()


def extract_refs(node: Node) -> list[str]:
    """提取 AST 中所有单元格引用（去重，保持出现顺序）。"""
    seen: set[str] = set()
    out: list[str] = []
    for n in walk(node):
        if isinstance(n, Cell) and n.ref not in seen:
            seen.add(n.ref)
            out.append(n.ref)
        elif isinstance(n, Range):
            # 区域按起止加入
            for ref in (n.start, n.end):
                if ref not in seen:
                    seen.add(ref)
                    out.append(ref)
    return out
