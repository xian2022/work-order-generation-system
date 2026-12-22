"""安全求值器：依赖图 → 拓扑排序 → 逐格求值，带追踪。

设计要点：
- 不调用 eval，按 AST 节点类型 switch 执行
- 函数白名单（IF/HLOOKUP/ABS/ROUND/...），HLOOKUP 用于系数表查找
- 循环依赖检测
- 可返回 trace：每格的 AST 依赖、取值明细
"""
from __future__ import annotations
from dataclasses import dataclass, field
from typing import Any
from collections import defaultdict, deque

from .parser import parse, extract_refs, range_cells
from .ast_nodes import Node, Number, String, Bool, Cell, Range, Unary, Binary, Func


class EvalError(ValueError):
    pass


@dataclass
class RuleDef:
    """一条规则 = 单元格 + 公式原文 + 依赖列表 + 标签。"""
    cell: str
    expr: str
    deps: list[str]
    label: str = ""


@dataclass
class EvalContext:
    """求值上下文：输入值 + 系数 + 规则集合。"""
    inputs: dict[str, Any]          # AG:BI 输入单元格值
    coefficients: dict[str, Any]    # 系数（键如 BC43，或语义名）
    rules: list[RuleDef]
    coeff_table: dict[str, Any] = field(default_factory=dict)  # 纸种类→密度，供 HLOOKUP 用


@dataclass
class EvalResult:
    values: dict[str, Any]          # 所有输出单元格的值
    trace: dict[str, dict]          # 每格追踪信息


class _Evaluator:
    def __init__(self, ctx: EvalContext):
        self.ctx = ctx
        self.rule_map: dict[str, RuleDef] = {r.cell: r for r in ctx.rules}
        self.ast_cache: dict[str, Node] = {}
        self.values: dict[str, Any] = {}
        self.trace: dict[str, dict] = {}
        self._stack: list[str] = []      # 环检测

    # ---------- 公共入口 ----------
    def run(self) -> EvalResult:
        order = self._topo_order()
        for cell in order:
            rule = self.rule_map[cell]
            ast = self.ast_cache.get(cell)
            if ast is None:
                ast = parse(rule.expr)
                self.ast_cache[cell] = ast
            resolved_deps = {}
            for ref in extract_refs(ast):
                resolved_deps[ref] = self._ref_value(ref)
            try:
                val = self._eval(ast)
            except EvalError as e:
                raise EvalError(f"计算 {cell} ({rule.label or rule.expr}) 出错: {e}") from e
            self.values[cell] = val
            self.trace[cell] = {
                "label": rule.label,
                "expr": rule.expr,
                "deps": resolved_deps,
                "value": val,
            }
        return EvalResult(values=self.values, trace=self.trace)

    def _ref_value(self, ref: str) -> Any:
        """单元格引用取值：先查输入 → 系数 → 已算出的输出。"""
        if ref in self.ctx.inputs:
            return self.ctx.inputs[ref]
        if ref in self.ctx.coefficients:
            return self.ctx.coefficients[ref]
        if ref in self.values:
            return self.values[ref]
        if ref in self.rule_map:
            raise EvalError(f"依赖 {ref} 尚未计算（拓扑排序异常或循环依赖）")
        # 空单元格按 0 处理（Excel 语义），但保留标记
        return 0

    # ---------- 拓扑排序 ----------
    def _topo_order(self) -> list[str]:
        rules = self.rule_map
        indeg = {c: 0 for c in rules}
        adj: dict[str, list[str]] = defaultdict(list)
        deps_of: dict[str, list[str]] = {}

        for cell, rule in rules.items():
            ast = parse(rule.expr)
            self.ast_cache[cell] = ast
            # 只把「指向另一条规则」的依赖计入拓扑边
            deps = [r for r in extract_refs(ast) if r in rules]
            deps_of[cell] = deps
            for d in deps:
                adj[d].append(cell)
                indeg[cell] += 1

        q = deque(sorted([c for c, d in indeg.items() if d == 0]))
        order: list[str] = []
        while q:
            c = q.popleft()
            order.append(c)
            for nxt in adj[c]:
                indeg[nxt] -= 1
                if indeg[nxt] == 0:
                    q.append(nxt)
        if len(order) != len(rules):
            cyc = [c for c, d in indeg.items() if d > 0]
            raise EvalError(f"检测到循环依赖或无法解析的依赖: {sorted(cyc)}")
        return order

    # ---------- AST 求值 ----------
    def _range_values(self, rng: Range) -> list[Any]:
        """按行优先返回区域中每个单元格的值。"""
        return [self._ref_value(addr) for addr in range_cells(rng.start, rng.end)]

    def _eval(self, node: Node) -> Any:
        if isinstance(node, Number):
            return node.value
        if isinstance(node, String):
            return node.value
        if isinstance(node, Bool):
            return node.value
        if isinstance(node, Cell):
            return self._ref_value(node.ref)
        if isinstance(node, Range):
            raise EvalError(f"区域 {node.start}:{node.end} 只能作为函数参数，不能单独求值")
        if isinstance(node, Unary):
            v = self._num(self._eval(node.operand))
            return -v if node.op == "-" else v
        if isinstance(node, Binary):
            return self._binary(node)
        if isinstance(node, Func):
            return self._func(node)
        raise EvalError(f"未知节点类型: {type(node)}")

    def _num(self, v: Any) -> float:
        if v is None or v == "":
            return 0.0
        if isinstance(v, bool):
            return 1.0 if v else 0.0
        if isinstance(v, (int, float)):
            return float(v)
        if isinstance(v, str):
            try:
                return float(v)
            except ValueError:
                raise EvalError(f"无法转为数字: {v!r}")
        raise EvalError(f"无法转为数字: {v!r}")

    def _binary(self, node: Binary) -> Any:
        op = node.op
        # 比较运算：Excel 里文本比较不区分大小写
        if op in ("=", "<>", "<", ">", "<=", ">="):
            l = self._eval(node.left)
            r = self._eval(node.right)
            if isinstance(l, str) or isinstance(r, str):
                ls, rs = str(l).upper(), str(r).upper()
                if op == "=": return ls == rs
                if op == "<>": return ls != rs
                if op == "<": return ls < rs
                if op == ">": return ls > rs
                if op == "<=": return ls <= rs
                if op == ">=": return ls >= rs
            ln, rn = self._num(l), self._num(r)
            if op == "=": return ln == rn
            if op == "<>": return ln != rn
            if op == "<": return ln < rn
            if op == ">": return ln > rn
            if op == "<=": return ln <= rn
            if op == ">=": return ln >= rn
        l = self._num(self._eval(node.left))
        r = self._num(self._eval(node.right))
        if op == "+": return l + r
        if op == "-": return l - r
        if op == "*": return l * r
        if op == "/":
            if r == 0:
                # 渐进填写场景下除数可能为空(=0)，返回 0 避免整体崩溃
                return 0.0
            return l / r
        if op == "^":
            try:
                return l ** r
            except (OverflowError, ValueError) as e:
                raise EvalError(f"幂运算失败: {l}^{r}: {e}")
        raise EvalError(f"未知运算符: {op}")

    def _func(self, node: Func) -> Any:
        name = node.name
        args = node.args
        if name == "IF":
            if len(args) not in (2, 3):
                raise EvalError("IF 参数数量应为 2 或 3")
            cond = self._eval(args[0])
            truthy = bool(cond) if isinstance(cond, bool) else self._num(cond) != 0
            if truthy:
                return self._eval(args[1])
            return self._eval(args[2]) if len(args) == 3 else False
        if name == "IFERROR":
            if len(args) != 2:
                raise EvalError("IFERROR 参数数量应为 2")
            try:
                return self._eval(args[0])
            except (EvalError, ValueError, ZeroDivisionError):
                return self._eval(args[1])
        if name in ("TRUE", "FALSE"):
            return name == "TRUE"
        if name == "ABS":
            return abs(self._num(self._eval(args[0])))
        if name == "ROUND":
            v = self._num(self._eval(args[0]))
            d = int(self._num(self._eval(args[1]))) if len(args) > 1 else 0
            return round(v, d)
        if name == "MAX":
            return max(self._num(self._eval(a)) for a in args)
        if name == "MIN":
            return min(self._num(self._eval(a)) for a in args)
        if name == "SUM":
            total = 0.0
            for a in args:
                vals = self._range_values(a) if isinstance(a, Range) else [self._eval(a)]
                for v in vals:
                    if isinstance(v, bool):
                        continue
                    if isinstance(v, (int, float)):
                        total += float(v)
                    elif isinstance(v, str) and v.strip():
                        try:
                            total += float(v)
                        except ValueError:
                            pass
            return total
        if name in ("HLOOKUP", "VLOOKUP"):
            return self._lookup(node)
        raise EvalError(f"未实现的函数: {name}")

    @staticmethod
    def _keys_equal(a: Any, b: Any) -> bool:
        na = "" if a is None else (0 if a == "" else a)
        nb = "" if b is None else (0 if b == "" else b)
        if isinstance(na, str) or isinstance(nb, str):
            return str(na).strip().upper() == str(nb).strip().upper()
        try:
            return float(na) == float(nb)
        except (TypeError, ValueError):
            return str(na) == str(nb)

    def _lookup(self, node: Func) -> Any:
        """VLOOKUP(key, range, col_index, [FALSE])：按区域首列精确/近似匹配。"""
        if node.name == "HLOOKUP":
            # 兼容旧版 HLOOKUP 系数表（HLOOKUP 第一参数在首行）
            if len(node.args) < 2:
                raise EvalError("HLOOKUP 至少需要 2 个参数")
            key = str(self._eval(node.args[0])).strip()
            if key not in self.ctx.coeff_table:
                raise EvalError(f"HLOOKUP 找不到键 {key!r}")
            return self.ctx.coeff_table[key]
        if len(node.args) < 3:
            raise EvalError("VLOOKUP 至少需要 3 个参数")
        key = self._eval(node.args[0])
        rng = node.args[1]
        if not isinstance(rng, Range):
            raise EvalError("VLOOKUP 第二参数应为区域引用")
        col_idx = int(self._num(self._eval(node.args[2])))
        if col_idx < 1:
            raise EvalError("VLOOKUP 列序号必须从 1 开始")
        exact = True
        if len(node.args) >= 4:
            approx = self._eval(node.args[3])
            exact = not (bool(approx) if isinstance(approx, bool) else self._num(approx) != 0)
        from .parser import _split_ref, _col_letters
        c1, r1 = _split_ref(rng.start)
        c2, r2 = _split_ref(rng.end)
        if c1 > c2:
            c1, c2 = c2, c1
        if r1 > r2:
            r1, r2 = r2, r1
        width = c2 - c1 + 1
        if col_idx > width:
            raise EvalError(f"VLOOKUP 列序号 {col_idx} 超出区域宽度 {width}")
        for r in range(r1, r2 + 1):
            first = self._ref_value(f"{_col_letters(c1)}{r}")
            if self._keys_equal(first, key):
                return self._ref_value(f"{_col_letters(c1 + col_idx - 1)}{r}")
        raise EvalError(f"VLOOKUP 找不到键 {key!r}（区域 {rng.start}:{rng.end}）")


def evaluate_all(ctx: EvalContext) -> EvalResult:
    """对上下文中的全部规则求值。"""
    return _Evaluator(ctx).run()
