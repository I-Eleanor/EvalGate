"""Closed metrics-v2 evaluator. Operators are data, never import paths."""
import json
import re

from .core import InsufficientEvidence

VERSION = "metrics-v2"
SENSITIVE = re.compile("password|secret|apikey|accesskey|token|authorization|cookie|privatekey", re.I)
RESERVED = {"script", "url", "headers", "method", "path", "eval", "command", "credential", "code",
            "passed", "verdict", "outcome", "success"}
TYPES = {bool: "boolean", int: "integer", str: "text"}


def name(s):
    return (isinstance(s, str) and re.fullmatch("[A-Za-z][A-Za-z0-9_]{0,31}", s)
            and s.lower() not in RESERVED and not SENSITIVE.search(re.sub("[^A-Za-z]", "", s)))


def fields(obj):
    return isinstance(obj, dict) and 1 <= len(obj) <= 8 and all(map(name, obj))


def integer(v):
    return type(v) is int and -(2**31) <= v < 2**31


def scalar(v):
    return (integer(v) or type(v) is bool or isinstance(v, str)
            and re.fullmatch("[A-Za-z0-9 _.,!?，。！？一-龥-]{1,128}", v) and v.strip()
            and not SENSITIVE.search(re.sub("[^A-Za-z]", "", v))
            and not re.search("bearer|sk-|[0-9]{7}", v, re.I))


def flat(obj):
    return fields(obj) and all(map(scalar, obj.values()))


def valid(rule):
    if not fields(rule) or not name(rule.get("field")):
        return False
    v = rule.get("value")
    if rule.get("op") == "near-v1":
        return (rule.keys() == {"op", "field", "value", "tolerance"} and integer(v)
                and integer(rule["tolerance"]) and rule["tolerance"] >= 0)
    if rule.keys() != {"op", "field", "value"}:
        return False
    if rule["op"] == "exact-v1":
        return scalar(v)
    return rule["op"] == "shape-v1" and fields(v) and all(t in TYPES.values() for t in v.values())


def accepts(case):
    return flat(case.inputs) and fields(case.expected) and all(map(valid, case.expected.values()))


def matches(rule, actual):
    v = rule["value"]
    match rule["op"]:
        case "exact-v1":
            return type(actual) is type(v) and actual == v
        case "shape-v1":
            return isinstance(actual, dict) and {k: TYPES[type(x)] for k, x in actual.items()} == v
        case "near-v1":
            return integer(actual) and abs(actual - v) <= rule["tolerance"]
        case _:
            raise InsufficientEvidence


def observe(reply, case, scope, obs):
    output, proof = reply.get("output"), reply.get("proof")
    if (set(reply) != {"deployment", "receipt", "output", "proof", "protocol"}
            or reply["protocol"] != VERSION or not isinstance(proof, str)
            or not re.fullmatch("[a-f0-9]{64}", proof) or not fields(output)
            or not all(scalar(v) or flat(v) for v in output.values())
            or len(json.dumps(output, ensure_ascii=False, separators=(",", ":")).encode()) > 4096
            or any(rule["field"] not in output for rule in case.expected.values())):
        raise InsufficientEvidence
    obs.facts.update(output=output, proof=proof, receipt=scope, status=200, deployment=reply["deployment"])
    for key, rule in sorted(case.expected.items()):
        field = rule["field"]
        actual = output[field]
        obs.assertions.append(dict(rule=key, expected=rule, actual=actual, passed=matches(rule, actual),
                                   evidenceRef=f"{scope}#/output/{field}"))
