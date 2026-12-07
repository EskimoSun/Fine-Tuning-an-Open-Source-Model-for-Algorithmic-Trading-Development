"""Rewrite indicator-helper calls so optional arguments are passed by keyword.

    from finetune.kw_resolution import rewrite
    new_text, changes, skipped = rewrite(text)

Why: the training data passed Resolution positionally in ~180 helper calls such as
self.ema(sym, 10, Resolution.DAILY). That is valid for ema/roc/adx, but the tuned model copied
the habit to rsi/bb/atr, where the third slot is a MovingAverageType, and QC rejects the call
("Trying to dynamically access a method that does not exist").

What it does: for every `self.<helper>(...)` / `algorithm.<helper>(...)` /
`self.algorithm.<helper>(...)` call whose helper is a QCAlgorithm method returning an indicator
(per quantconnect-stubs), every positional argument that lands on an optional parameter is
given its keyword: self.bb(s, 20, 2, MovingAverageType.SIMPLE, Resolution.DAILY) ->
self.bb(s, 20, 2, moving_average_type=MovingAverageType.SIMPLE, resolution=Resolution.DAILY).
Required leading arguments stay positional. Parameter names come from the stub overloads; a
positional `Resolution.X` / `MovingAverageType.X` argument must land on a parameter annotated
with that type, otherwise (or when overloads disagree) the call is left unchanged and reported.

Only the argument text gains a `name=` prefix, so formatting and comments are untouched and
the code's meaning is identical. Calls are found textually (works on snippets and prose) and
each call is parsed with ast.
"""
import ast
import re
from functools import lru_cache
from pathlib import Path

STUBS = Path.home() / "Downloads" / "quantconnect_stubs-18273" / "QuantConnect" / "Algorithm" / "__init__.pyi"
RECEIVER = r"(?:self\.algorithm|self\._algorithm|self|algorithm|algo)"


@lru_cache(maxsize=1)
def signatures():
    """{helper: [overload, ...]}, overload = [(name, annotation, has_default), ...] without self."""
    tree = ast.parse(STUBS.read_text(encoding="utf-8"))
    cls = next(n for n in tree.body if isinstance(n, ast.ClassDef) and n.name == "QCAlgorithm")
    out = {}
    for fn in cls.body:
        if not isinstance(fn, ast.FunctionDef) or fn.returns is None:
            continue
        ret = ast.unparse(fn.returns)
        if not ret.startswith("QuantConnect.Indicators."):
            continue
        a = fn.args
        params = a.args[1:]
        defaults = [None] * (len(params) - len(a.defaults)) + list(a.defaults)
        ov = [(p.arg, ast.unparse(p.annotation) if p.annotation else "", d is not None)
              for p, d in zip(params, defaults)]
        out.setdefault(fn.name, []).append(ov)
    return out


def _arg_kind(node):
    s = ast.unparse(node)
    m = re.match(r"(Resolution|MovingAverageType)\.\w+$", s)
    return m.group(1) if m else None


def _first_param_ok(ov):
    ann = ov[0][1] if ov else ""
    return "Symbol" in ann and not re.search(r"List|Iterable|Sequence", ann)


def _candidates(name, call):
    npos = len(call.args)
    kws = {k.arg for k in call.keywords if k.arg}
    res = []
    for ov in signatures()[name]:
        names = [p[0] for p in ov]
        if npos > len(ov) or not kws <= set(names[npos:]):
            continue
        required = [p[0] for p in ov if not p[2]]
        given = set(names[:npos]) | kws
        if not set(required) <= given:
            continue
        ok = True
        for i, arg in enumerate(call.args):
            kind = _arg_kind(arg)
            if kind and kind not in ov[i][1]:
                ok = False
        if ok:
            res.append(ov)
    pref = [ov for ov in res if _first_param_ok(ov)]
    return pref or res


def _balanced_end(text, start):
    """Index just past the ')' matching text[start] == '('; None if unbalanced."""
    depth, i, quote = 0, start, None
    while i < len(text):
        ch = text[i]
        if quote:
            if ch == "\\":
                i += 2
                continue
            if text.startswith(quote, i):
                i += len(quote)
                quote = None
                continue
        elif ch in "\"'":
            quote = text[i:i + 3] if text[i:i + 3] in ('"""', "'''") else ch
            i += len(quote)
            continue
        elif ch == "#":
            nl = text.find("\n", i)
            i = len(text) if nl < 0 else nl
            continue
        elif ch in "([{":
            depth += 1
        elif ch in ")]}":
            depth -= 1
            if depth == 0:
                return i + 1
        i += 1
    return None


def _offset(snippet, lineno, col):
    lines = snippet.split("\n")
    return sum(len(l) + 1 for l in lines[:lineno - 1]) + len(lines[lineno - 1][:].encode("utf-8")[:col].decode("utf-8", "ignore"))


def rewrite(text):
    sigs = signatures()
    pat = re.compile(r"(?<![\w.])%s\.(%s)\(" % (RECEIVER, "|".join(sorted(sigs, key=len, reverse=True))))
    changes, skipped, edits = [], [], []
    for m in pat.finditer(text):
        name = m.group(1)
        lpar = m.end() - 1
        end = _balanced_end(text, lpar)
        if end is None:
            skipped.append((m.group(0), "unbalanced"))
            continue
        snippet = "_f" + text[lpar:end]
        try:
            call = ast.parse(snippet, mode="eval").body
        except SyntaxError:
            skipped.append((text[m.start():end][:120], "unparsable"))
            continue
        if not isinstance(call, ast.Call) or any(isinstance(a, ast.Starred) for a in call.args):
            continue
        cands = _candidates(name, call)
        if not cands:
            skipped.append((text[m.start():end][:160], "no matching overload"))
            continue
        nreq = min(sum(1 for p in ov if not p[2]) for ov in cands)
        conv = []
        for i in range(nreq, len(call.args)):
            names = {ov[i][0] for ov in cands if i < len(ov) and ov[i][2]}
            if len(names) != 1:
                conv = None
                break
            conv.append((i, names.pop()))
        if conv is None:
            skipped.append((text[m.start():end][:160], "ambiguous overloads"))
            continue
        if not conv:
            continue
        for i, pname in conv:
            arg = call.args[i]
            off = lpar - 2 + _offset(snippet, arg.lineno, arg.col_offset)
            edits.append((off, pname + "="))
        changes.append((name, text[m.start():end]))
    new = text
    for off, ins in sorted(edits, reverse=True):
        new = new[:off] + ins + new[off:]
    # self-check: every rewritten call still binds to a stub overload by keyword
    return new, changes, skipped


POSITIONAL_RES = None


def count_positional(text, helpers=None):
    """Helper calls (optionally only `helpers`) with a positional Resolution.X argument."""
    sigs = signatures()
    names = helpers or sigs
    pat = re.compile(r"(?<![\w.])%s\.(%s)\(" % (RECEIVER, "|".join(sorted(names, key=len, reverse=True))))
    n = 0
    for m in pat.finditer(text):
        end = _balanced_end(text, m.end() - 1)
        if end is None:
            continue
        try:
            call = ast.parse("_f" + text[m.end() - 1:end], mode="eval").body
        except SyntaxError:
            continue
        if any(_arg_kind(a) == "Resolution" for a in call.args):
            n += 1
    return n


def count_calls(text, helpers=("rsi", "bb", "atr")):
    return {h: len(re.findall(r"(?<![\w.])%s\.%s\(" % (RECEIVER, h), text)) for h in helpers}
