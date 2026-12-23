"""Arithmetic evaluator walking the AST: no eval(), no attribute access."""

import ast
import math
import operator

_BINARY = {
    ast.Add: operator.add,
    ast.Sub: operator.sub,
    ast.Mult: operator.mul,
    ast.Div: operator.truediv,
    ast.FloorDiv: operator.floordiv,
    ast.Mod: operator.mod,
    ast.Pow: operator.pow,
}
_UNARY = {ast.UAdd: operator.pos, ast.USub: operator.neg}
_FUNCTIONS = {
    "sqrt": math.sqrt,
    "pow": operator.pow,
    "abs": abs,
    "round": round,
    "min": min,
    "max": max,
}
_CONSTANTS = {"pi": math.pi, "e": math.e}

MAX_LENGTH = 500
MAX_BITS = 10_000  # keeps 9**9**9 from freezing the server


def _check_power(base, exponent) -> None:
    if isinstance(base, int) and isinstance(exponent, int) and abs(base) > 1:
        if base.bit_length() * exponent > MAX_BITS:
            raise ValueError("result too large")


def _eval(node: ast.AST):
    if isinstance(node, ast.Constant) and type(node.value) in (int, float):
        return node.value
    if isinstance(node, ast.Name) and node.id in _CONSTANTS:
        return _CONSTANTS[node.id]
    if isinstance(node, ast.UnaryOp) and type(node.op) in _UNARY:
        return _UNARY[type(node.op)](_eval(node.operand))
    if isinstance(node, ast.BinOp) and type(node.op) in _BINARY:
        left, right = _eval(node.left), _eval(node.right)
        if isinstance(node.op, ast.Pow):
            _check_power(left, right)
        result = _BINARY[type(node.op)](left, right)
    elif (
        isinstance(node, ast.Call)
        and isinstance(node.func, ast.Name)
        and node.func.id in _FUNCTIONS
        and not node.keywords
    ):
        args = [_eval(a) for a in node.args]
        if node.func.id == "pow":
            if len(args) != 2:
                raise ValueError("pow takes two arguments")
            _check_power(*args)
        result = _FUNCTIONS[node.func.id](*args)
    else:
        raise ValueError("unsupported expression")
    if isinstance(result, int) and result.bit_length() > MAX_BITS:
        raise ValueError("result too large")
    return result


def evaluate(expression: str):
    """Evaluate an arithmetic expression, raising on anything else."""
    if len(expression) > MAX_LENGTH:
        raise ValueError("expression too long")
    return _eval(ast.parse(expression, mode="eval").body)
