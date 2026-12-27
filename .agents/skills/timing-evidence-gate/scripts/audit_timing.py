#!/usr/bin/env python3
"""Compare declared normalized timing evidence, not native signoff reports."""
import argparse
from decimal import Decimal, localcontext
import json
import os
from pathlib import Path
import re
import stat
import sys

MAX_BYTES = 1_000_000
MAX_RUNS = 500
MAX_CORNERS = 32
TOKEN = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.:+/-]{0,79}\Z")
CONTEXT = ("design_id", "technology", "flow_stage", "constraints_id", "toolchain_id")
RUN_KEYS = ("run_id", "context", "units", "period", "routing_drc", "corners")
SCALE = {"ps": Decimal(1), "ns": Decimal(1000)}

class Invalid(ValueError):
    pass

def pairs(items):
    result = {}
    for k, v in items:
        if k in result:
            raise Invalid("duplicate JSON key")
        result[k] = v
    return result

def reject_constant(_):
    raise Invalid("nonfinite JSON number")

def obj(value, permitted, mandatory=()):
    if not isinstance(value, dict):
        raise Invalid("expected object")
    if set(value) - set(permitted):
        raise Invalid("unexpected object key")
    if set(mandatory) - set(value):
        raise Invalid("missing mandatory object key")
    return value

def token(v):
    if not isinstance(v, str) or not TOKEN.fullmatch(v):
        raise Invalid("invalid identifier")
    return v

def amount(v):
    if type(v) not in (int, Decimal):
        raise Invalid("time must be a JSON number")
    d = Decimal(v)
    if not d.is_finite() or len(d.as_tuple().digits) > 30 or not -20 <= d.as_tuple().exponent <= 20:
        raise Invalid("time outside supported decimal precision/range")
    if d.copy_abs() > Decimal("1e12"):
        raise Invalid("time outside supported range")
    return d

def fmt(d):
    # Avoid binary-float conversion and keep all represented signed bits.
    if d == 0:
        return "0"
    s = format(d, "f")
    return s.rstrip("0").rstrip(".") if "." in s else s

def read(path):
    # Bounded local regular file; avoid devices, pipes, and large input.
    flags = os.O_RDONLY | getattr(os, "O_NONBLOCK", 0)
    with os.fdopen(os.open(path, flags), "rb") as f:
        info = os.fstat(f.fileno())
        if not stat.S_ISREG(info.st_mode) or info.st_size > MAX_BYTES:
            raise Invalid("input must be a regular file at most 1 MB")
        data = f.read(MAX_BYTES + 1)
        if len(data) > MAX_BYTES:
            raise Invalid("input exceeds 1 MB")
    return json.loads(data.decode("utf-8"), object_pairs_hook=pairs,
                      parse_float=Decimal, parse_constant=reject_constant)

def validate(data):
    root = obj(data, ("schema_version", "reference_context", "required_corners", "runs"),
               ("schema_version", "reference_context", "required_corners", "runs"))
    if type(root["schema_version"]) is not int or root["schema_version"] != 1:
        raise Invalid("unsupported schema version")
    reference = obj(root["reference_context"], CONTEXT, CONTEXT)
    for v in reference.values():
        token(v)
    if reference["flow_stage"] != "post-route":
        raise Invalid("reference must be post-route")
    required = root["required_corners"]
    if not isinstance(required, list) or not 1 <= len(required) <= MAX_CORNERS:
        raise Invalid("required_corners must contain 1–32 names")
    required = [token(c) for c in required]
    if len({c.casefold() for c in required}) != len(required):
        raise Invalid("duplicate or case-ambiguous required corner")
    runs = root["runs"]
    if not isinstance(runs, list) or not 1 <= len(runs) <= MAX_RUNS:
        raise Invalid("runs must contain 1–500 records")
    seen = set()
    for run in runs:
        obj(run, RUN_KEYS, ("run_id",))
        name = token(run["run_id"])
        if name.casefold() in seen:
            raise Invalid("duplicate or case-ambiguous run_id")
        seen.add(name.casefold())
        if "context" in run:
            for v in obj(run["context"], CONTEXT).values():
                token(v)
        if "units" in run and (not isinstance(run["units"], str) or run["units"] not in SCALE):
            raise Invalid("units must be ps or ns")
        if "period" in run and amount(run["period"]) <= 0:
            raise Invalid("period must be positive")
        if "routing_drc" in run and (type(run["routing_drc"]) is not int or not 0 <= run["routing_drc"] <= 10**9):
            raise Invalid("routing_drc must be a nonnegative integer <= 1e9")
        if "corners" in run:
            corners = run["corners"]
            if not isinstance(corners, dict) or len(corners) > MAX_CORNERS:
                raise Invalid("corners must be an object of up to 32 names")
            for name in corners:
                token(name)
            if len({c.casefold() for c in corners}) != len(corners):
                raise Invalid("case-ambiguous corner")
            if set(corners) - set(required):
                raise Invalid("undeclared corner: update required_corners or remove non-comparable evidence explicitly")
            for values in corners.values():
                for value in obj(values, ("setup", "hold")).values():
                    amount(value)
    return reference, required, runs

def evaluate(data):
    reference, required, runs = validate(data)
    rows = []
    eligible = []
    with localcontext() as ctx:
        ctx.prec = 70
        for run in runs:
            missing, mismatch, violations, zero = [], [], [], []
            details = {}
            period_ps = None
            for k in ("context", "units", "period", "routing_drc", "corners"):
                if k not in run:
                    missing.append(k)
            for k in CONTEXT:
                if k not in run.get("context", {}):
                    missing.append("context." + k)
                elif run["context"][k] != reference[k]:
                    mismatch.append("context." + k)
            scale = SCALE.get(run.get("units"))
            if scale is not None and "period" in run:
                period_ps = amount(run["period"]) * scale
                if not Decimal("1e-9") <= period_ps <= Decimal("1e15"):
                    raise Invalid("normalized period outside supported range (1e-9 to 1e15 ps)")
            if run.get("routing_drc", 0) > 0:
                violations.append("routing_drc")
            for c in required:
                values = run.get("corners", {}).get(c, {})
                details[c] = {}
                for check in ("setup", "hold"):
                    key = c + "." + check
                    if check not in values:
                        missing.append("corners." + key)
                        continue
                    value = amount(values[check])
                    if scale is not None:
                        details[c][check + "_ps"] = fmt(value * scale)
                    if value < 0:
                        violations.append(key)
                    elif value == 0:
                        zero.append(key)
            if mismatch:
                status = "NOT_COMPARABLE"
            elif missing:
                status = "INCOMPLETE"
            elif violations:
                status = "FAIL"
            elif zero:
                status = "REVIEW_ZERO_MARGIN"
            else:
                status = "PASS"
                eligible.append((period_ps, run["run_id"]))
            rows.append({
                "run_id": run["run_id"], "status": status,
                "period_ps": None if period_ps is None else fmt(period_ps),
                "declared_clock_mhz": None if period_ps is None else
                    format((Decimal(1_000_000) / period_ps).quantize(Decimal("0.000001")), "f"),
                "corners": details, "routing_drc": run.get("routing_drc"),
                "missing": missing, "mismatch": mismatch,
                "violations": violations, "zero_margin": zero,
            })
        winners = []
        if eligible:
            minimum = min(p for p, _ in eligible)
            winners = sorted(name for p, name in eligible if p == minimum)
        return {
            "schema_version": 1, "reference_context": reference,
            "required_corners": required, "runs": rows,
            "fastest_eligible_run_ids": winners,
            "result": "PASS" if winners else "NO_ELIGIBLE_RUN",
            "scope": "Declared local normalized evidence only; no signoff certification or measured silicon frequency.",
        }

def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("input", type=Path, help="normalized evidence JSON")
    args = parser.parse_args(argv)
    try:
        report = evaluate(read(args.input))
    except Invalid as exc:
        # All validation diagnostics are fixed strings, never input contents.
        print("ERROR: " + str(exc), file=sys.stderr)
        return 2
    except (OSError, UnicodeError, ValueError, RecursionError, ArithmeticError):
        # Avoid printing arbitrary input/path contents in diagnostics.
        print("ERROR: malformed, unreadable or unsupported timing evidence.", file=sys.stderr)
        return 2
    print(json.dumps(report, ensure_ascii=True, indent=2))
    return 0 if report["fastest_eligible_run_ids"] else 1

if __name__ == "__main__":
    sys.exit(main())
