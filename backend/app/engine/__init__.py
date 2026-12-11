"""规则引擎：词法分析 → 递归下降解析 AST → 安全求值 + 依赖收集。"""
from .lexer import tokenize, Token, TokenType
from .parser import parse, extract_refs
from .evaluator import evaluate_all, EvalContext, EvalError, EvalResult, RuleDef

__all__ = [
    "tokenize", "Token", "TokenType", "parse", "extract_refs",
    "evaluate_all", "EvalContext", "EvalError", "EvalResult", "RuleDef",
]
