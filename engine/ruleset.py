"""Ruleset DSL: a safe, schema-validated condition->action language.

A ruleset is a priority-ordered list of rules. Each tick the engine evaluates
rules top-to-bottom and fires the FIRST whose condition matches. Conditions are
parsed by a small recursive-descent parser and evaluated against a flat dict of
sensor values. There is NO `eval`, no code execution, no loops -> safe + fast.

Public API:
    parse_condition(expr) -> AST                # raises ParseError on bad input
    eval_condition(ast, sensors) -> bool
    validate(ruleset, arena) -> list[str]       # [] means valid
    decide(ruleset, sensors) -> (action, params)
"""
from __future__ import annotations

import re
from typing import Any

# --- tokenizer -------------------------------------------------------------

_TOKEN_RE = re.compile(
    r"""\s*(?:
        (?P<number>\d+(?:\.\d+)?)
      | (?P<op>&&|\|\||==|!=|<=|>=|<|>|!|\(|\))
      | (?P<ident>[A-Za-z_][A-Za-z0-9_.]*)
    )""",
    re.VERBOSE,
)

_KEYWORDS = {"true": True, "false": False}


class ParseError(Exception):
    pass


def _tokenize(expr: str):
    pos, tokens = 0, []
    while pos < len(expr):
        m = _TOKEN_RE.match(expr, pos)
        if not m or m.end() == pos:
            if expr[pos:].strip() == "":
                break
            raise ParseError(f"Unexpected character in: {expr[pos:]!r}")
        pos = m.end()
        if m.group("number") is not None:
            tokens.append(("num", float(m.group("number"))))
        elif m.group("op") is not None:
            tokens.append(("op", m.group("op")))
        else:
            ident = m.group("ident")
            if ident in _KEYWORDS:
                tokens.append(("bool", _KEYWORDS[ident]))
            else:
                tokens.append(("var", ident))
    tokens.append(("eof", None))
    return tokens


# --- parser (precedence: || < && < ! < comparison < primary) ---------------

_CMP_OPS = {"<", "<=", ">", ">=", "==", "!="}


class _Parser:
    def __init__(self, tokens):
        self.toks = tokens
        self.i = 0

    def _peek(self):
        return self.toks[self.i]

    def _next(self):
        t = self.toks[self.i]
        self.i += 1
        return t

    def parse(self):
        node = self._or()
        if self._peek()[0] != "eof":
            raise ParseError(f"Unexpected trailing token: {self._peek()}")
        return node

    def _or(self):
        node = self._and()
        while self._peek() == ("op", "||"):
            self._next()
            node = ("or", node, self._and())
        return node

    def _and(self):
        node = self._not()
        while self._peek() == ("op", "&&"):
            self._next()
            node = ("and", node, self._not())
        return node

    def _not(self):
        if self._peek() == ("op", "!"):
            self._next()
            return ("not", self._not())
        return self._cmp()

    def _cmp(self):
        node = self._primary()
        t = self._peek()
        if t[0] == "op" and t[1] in _CMP_OPS:
            self._next()
            return ("cmp", t[1], node, self._primary())
        return node

    def _primary(self):
        t = self._peek()
        if t == ("op", "("):
            self._next()
            node = self._or()
            if self._next() != ("op", ")"):
                raise ParseError("Expected ')'")
            return node
        if t[0] in ("num", "bool", "var"):
            self._next()
            return t
        raise ParseError(f"Unexpected token: {t}")


def parse_condition(expr: str):
    """Parse a condition string into an AST. Raises ParseError if invalid."""
    return _Parser(_tokenize(str(expr))).parse()


def collect_vars(ast, out: set[str]) -> None:
    """Collect every sensor variable referenced by an AST."""
    if not isinstance(ast, tuple):
        return
    if ast[0] == "var":
        out.add(ast[1])
        return
    for child in ast[1:]:
        collect_vars(child, out)


# --- evaluation ------------------------------------------------------------

def eval_condition(ast, sensors: dict[str, Any]) -> bool:
    k = ast[0]
    if k == "or":
        return bool(eval_condition(ast[1], sensors)) or bool(eval_condition(ast[2], sensors))
    if k == "and":
        return bool(eval_condition(ast[1], sensors)) and bool(eval_condition(ast[2], sensors))
    if k == "not":
        return not bool(eval_condition(ast[1], sensors))
    if k == "cmp":
        op, a, b = ast[1], _value(ast[2], sensors), _value(ast[3], sensors)
        if op == "<":
            return a < b
        if op == "<=":
            return a <= b
        if op == ">":
            return a > b
        if op == ">=":
            return a >= b
        if op == "==":
            return a == b
        if op == "!=":
            return a != b
    # bare primary used as a boolean (e.g. `true`)
    return bool(_value(ast, sensors))


def _value(node, sensors):
    k = node[0]
    if k == "num":
        return node[1]
    if k == "bool":
        return node[1]
    if k == "var":
        return sensors.get(node[1], 0)
    # nested boolean expression used where a value is expected
    return eval_condition(node, sensors)


# --- validation + decision -------------------------------------------------

def validate(ruleset: dict, arena) -> list[str]:
    """Return a list of human-readable errors. Empty list == valid."""
    errors: list[str] = []
    if not isinstance(ruleset, dict):
        return ["ruleset must be a JSON object"]

    rules = ruleset.get("rules")
    if not isinstance(rules, list) or not rules:
        return ["ruleset.rules must be a non-empty array"]

    valid_sensors = set(arena.sensors())
    action_specs = {a.name: a for a in arena.actions()}

    for idx, rule in enumerate(rules):
        where = f"rules[{idx}]"
        if not isinstance(rule, dict):
            errors.append(f"{where} must be an object")
            continue
        cond = rule.get("if")
        if cond is None:
            errors.append(f"{where}.if is required")
        else:
            try:
                ast = parse_condition(cond)
                used: set[str] = set()
                collect_vars(ast, used)
                unknown = used - valid_sensors
                if unknown:
                    errors.append(
                        f"{where}.if uses unknown sensor(s): {sorted(unknown)}. "
                        f"Valid sensors: {sorted(valid_sensors)}"
                    )
            except ParseError as e:
                errors.append(f"{where}.if parse error: {e}")

        action = rule.get("do")
        if action not in action_specs:
            errors.append(
                f"{where}.do={action!r} is not a valid action. "
                f"Valid actions: {sorted(action_specs)}"
            )
        else:
            spec = action_specs[action]
            params = rule.get("params") or {}
            for req in spec.required_params:
                if req not in params:
                    errors.append(f"{where}.params missing required '{req}'")
            target = params.get("target")
            if "target" in spec.required_params and target not in spec.targets:
                errors.append(
                    f"{where}.params.target={target!r} invalid. "
                    f"Valid targets: {sorted(spec.targets)}"
                )
    return errors


def compile_ruleset(ruleset: dict) -> list[tuple]:
    """Pre-parse conditions once so the sim loop is cheap. Returns
    a list of (ast, action_name, params) tuples."""
    compiled = []
    for rule in ruleset["rules"]:
        compiled.append((parse_condition(rule["if"]), rule["do"], rule.get("params") or {}))
    return compiled


def decide(compiled: list[tuple], sensors: dict[str, Any]) -> tuple[str, dict]:
    """Return (action, params) for the first matching rule, else ('wait', {})."""
    for ast, action, params in compiled:
        if eval_condition(ast, sensors):
            return action, params
    return "wait", {}
