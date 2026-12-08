#!/usr/bin/env python3
"""Validate case JSON files: schema, math, and number provenance.

Usage: python3 validate.py            # all cases in cases/, then rewrites cases/index.json
       python3 validate.py cases/x.json
Exits non-zero on any failure.
"""
import ast, json, operator, re, sys
from pathlib import Path

ROOT = Path(__file__).parent
WHITELIST = {0, 1, 2, 4, 10, 12, 52, 100, 365, 1000, 1e6, 1e9, 0.5}
LIVE_REQ = ["id", "title", "industry", "type", "format", "difficulty", "minutes", "prompt",
            "clarifying", "structure", "exhibits", "math", "brainstorm", "pushback",
            "recommendation", "rubricAnchors", "mustHit"]
CASEY_REQ = ["id", "title", "industry", "type", "format", "difficulty", "minutes", "prompt",
             "exhibits", "questions", "pitchPrompt"]
CHARTS = {"table", "bar", "stacked", "line", "waterfall", "costcurve"}
OPS = {ast.Add: operator.add, ast.Sub: operator.sub, ast.Mult: operator.mul,
       ast.Div: operator.truediv, ast.Pow: operator.pow, ast.USub: operator.neg, ast.UAdd: operator.pos}
NUM_RE = re.compile(r"-?\d[\d,]*\.?\d*|-?\.\d+")


def numbers_in(text):
    """All numbers a reader could see in text; '38%' also yields 0.38, '1.2B' stays 1.2."""
    out = set()
    for m in NUM_RE.finditer(str(text)):
        s = m.group().replace(",", "")
        try:
            v = float(s)
        except ValueError:
            continue
        out |= {v, abs(v), round(v / 100, 10)}
    return out


def visible_numbers(case):
    """Numbers the candidate sees or can get by asking: prompt, exhibits, clarifying answers, question text."""
    parts = [case.get("prompt", "")]
    for e in case.get("exhibits", []):
        parts += [e.get("title", ""), e.get("units", ""), e.get("footnote", ""), json.dumps(e.get("columns", [])), json.dumps(e.get("rows", []))]
    parts += [c.get("a", "") for c in case.get("clarifying", [])]
    parts += [m.get("q", "") for m in case.get("math", [])]
    parts += [q.get("q", "") for q in case.get("questions", [])]
    if case.get("sizing"):
        parts += [case["sizing"].get("q", ""), json.dumps(case["sizing"].get("givens", ""))]
    nums = set()
    for p in parts:
        nums |= numbers_in(p)
    return nums


def safe_eval(expr, env):
    def ev(n):
        if isinstance(n, ast.Expression):
            return ev(n.body)
        if isinstance(n, ast.Constant) and isinstance(n.value, (int, float)):
            return n.value
        if isinstance(n, ast.BinOp) and type(n.op) in OPS:
            return OPS[type(n.op)](ev(n.left), ev(n.right))
        if isinstance(n, ast.UnaryOp) and type(n.op) in OPS:
            return OPS[type(n.op)](ev(n.operand))
        if isinstance(n, ast.Name) and n.id in env:
            return env[n.id]
        raise ValueError(f"disallowed token in calc: {ast.dump(n)[:60]}")
    return ev(ast.parse(expr, mode="eval"))


def literals(expr):
    return [n.value for n in ast.walk(ast.parse(expr, mode="eval")) if isinstance(n, ast.Constant)]


def close(a, b, tol):
    return abs(a - b) <= max(tol, 1e-9 * max(1, abs(b)))


def check_calcs(items, seen, errs, label):
    env = {}
    for m in items:
        mid = m.get("id", "?")
        if "calc" not in m:
            continue
        try:
            val = safe_eval(m["calc"], env)
        except Exception as e:
            errs.append(f"{label} {mid}: calc error: {e}")
            continue
        tol = m.get("tolerance", 0.01 * abs(m["answer"]) if isinstance(m.get("answer"), (int, float)) else 0)
        if not isinstance(m.get("answer"), (int, float)) or not close(val, m["answer"], tol):
            errs.append(f"{label} {mid}: calc={val:.6g} but answer={m.get('answer')}")
        for lit in literals(m["calc"]):
            if lit not in seen and abs(lit) not in WHITELIST:
                errs.append(f"{label} {mid}: literal {lit} in calc not visible in prompt/exhibits/clarifying")
        env[mid] = m["answer"] if isinstance(m.get("answer"), (int, float)) else val


def validate(path):
    errs = []
    try:
        c = json.loads(Path(path).read_text())
    except Exception as e:
        return [f"invalid JSON: {e}"]
    fmt = c.get("format")
    req = CASEY_REQ if fmt == "casey" else LIVE_REQ
    errs += [f"missing field: {k}" for k in req if k not in c]
    if c.get("id") and Path(path).stem != c["id"]:
        errs.append(f"id '{c['id']}' != filename")
    ex = c.get("exhibits", [])
    lo, hi = (2, 4) if fmt == "live" else (2, 6)
    if not lo <= len(ex) <= hi:
        errs.append(f"{len(ex)} exhibits (want {lo}-{hi})")
    for e in ex:
        if e.get("chart") not in CHARTS:
            errs.append(f"exhibit {e.get('id')}: bad chart {e.get('chart')}")
        cols = e.get("columns", [])
        for r in e.get("rows", []):
            if len(r) != len(cols):
                errs.append(f"exhibit {e.get('id')}: row {r[:1]} has {len(r)} cells, {len(cols)} columns")
        if fmt == "live":
            errs += [f"exhibit {e.get('id')}: missing {k}" for k in ("trigger", "insight") if not e.get(k)]
    seen = visible_numbers(c)
    if fmt == "live":
        if len(c.get("math", [])) < 2:
            errs.append("need >= 2 math questions")
        for m in c.get("math", []):
            errs += [f"math {m.get('id')}: missing {k}" for k in ("id", "q", "steps", "calc", "answer", "unit", "commonError", "hints") if k not in m]
            if len(m.get("hints", [])) != 3:
                errs.append(f"math {m.get('id')}: need exactly 3 hints")
        check_calcs(c.get("math", []), seen, errs, "math")
        if len(c.get("pushback", [])) < 3:
            errs.append("need >= 3 pushback lines")
        if len(c.get("brainstorm", {}).get("buckets", [])) < 3:
            errs.append("brainstorm needs >= 3 buckets")
    else:
        qs = c.get("questions", [])
        if not 7 <= len(qs) <= 10:
            errs.append(f"{len(qs)} Casey questions (want 7-10)")
        for q in qs:
            t = q.get("type")
            if t not in ("mcq", "multi", "numeric", "text"):
                errs.append(f"question {q.get('id')}: bad type {t}")
            if t in ("mcq", "multi") and not q.get("options"):
                errs.append(f"question {q.get('id')}: options missing")
            if t == "mcq" and not isinstance(q.get("answer"), int):
                errs.append(f"question {q.get('id')}: mcq answer must be option index")
            if t == "multi" and not isinstance(q.get("answer"), list):
                errs.append(f"question {q.get('id')}: multi answer must be list of indexes")
        check_calcs([q for q in qs if q.get("type") == "numeric"], seen, errs, "question")
    return errs


def main(argv):
    files = [Path(a) for a in argv] or sorted((ROOT / "cases").glob("*.json"))
    files = [f for f in files if f.name != "index.json"]
    bad = 0
    for f in files:
        errs = validate(f)
        print(("FAIL " if errs else "ok   ") + f.name)
        for e in errs:
            print("     - " + e)
        bad += bool(errs)
    print(f"\n{len(files) - bad}/{len(files)} cases pass")
    if not argv:  # full run: regenerate the manifest the site reads
        keys = ["id", "title", "industry", "type", "format", "difficulty", "minutes"]
        man = [{k: json.loads(f.read_text()).get(k) for k in keys} for f in files if not validate(f)]
        (ROOT / "cases/index.json").write_text(json.dumps(man, indent=1) + "\n")
        print(f"wrote cases/index.json ({len(man)} valid cases)")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
