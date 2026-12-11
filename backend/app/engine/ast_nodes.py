"""公式 AST 节点定义。"""
from __future__ import annotations
from dataclasses import dataclass, field
from typing import Any


class Node:
    pass


@dataclass
class Number(Node):
    value: float

    def __repr__(self):
        return f"N({self.value})"


@dataclass
class String(Node):
    value: str

    def __repr__(self):
        return f"S({self.value!r})"


@dataclass
class Bool(Node):
    value: bool

    def __repr__(self):
        return f"B({self.value})"


@dataclass
class Cell(Node):
    ref: str                      # 归一化单元格地址，如 AI14

    def __repr__(self):
        return f"C({self.ref})"


@dataclass
class Range(Node):
    start: str
    end: str

    def __repr__(self):
        return f"R({self.start}:{self.end})"


@dataclass
class Unary(Node):
    op: str
    operand: Node

    def __repr__(self):
        return f"U({self.op}{self.operand})"


@dataclass
class Binary(Node):
    op: str
    left: Node
    right: Node

    def __repr__(self):
        return f"Bin({self.left}{self.op}{self.right})"


@dataclass
class Func(Node):
    name: str
    args: list[Node] = field(default_factory=list)

    def __repr__(self):
        return f"F({self.name},{','.join(map(str,self.args))})"


def walk(node: Node):
    """深度优先遍历所有子节点。"""
    yield node
    if isinstance(node, Unary):
        yield from walk(node.operand)
    elif isinstance(node, Binary):
        yield from walk(node.left)
        yield from walk(node.right)
    elif isinstance(node, Func):
        for a in node.args:
            yield from walk(a)
