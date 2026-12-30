"""trajectory-v1: match capabilities on a DAG, independently check committed rows."""
import json
import re

from . import metrics
from .core import InsufficientEvidence

VERSION = "trajectory-v1"
RULES = ("selection", "arguments", "dependencies", "redundancy", "recovery", "effects")


def valid_plan(plan):
    if not isinstance(plan, dict) or plan.keys() != {"goals", "write", "values"}:
        return False
    goals = plan["goals"]
    if not metrics.fields(goals) or not metrics.name(plan["write"]) or plan["write"] not in goals:
        return False
    tools = set()
    for goal in goals.values():
        if not isinstance(goal, dict) or goal.keys() != {"tools", "after", "args"}:
            return False
        names, deps = goal["tools"], goal["after"]
        if not (metrics.flat(goal["args"]) and isinstance(names, list) and 1 <= len(names) <= 4
                and isinstance(deps, list) and len(deps) < len(goals)
                and all(map(metrics.name, names + deps)) and len(set(names)) == len(names)
                and not tools.intersection(names) and len(deps) == len(set(deps))):
            return False
        tools.update(names)
    done = set()
    while len(done) < len(goals):
        ready = {k for k, g in goals.items() if done.issuperset(g["after"])} - done
        if not ready:
            return False
        done.update(ready)
    return metrics.flat(plan["values"])


def valid_trace(output):
    if not isinstance(output, dict) or output.keys() != {"steps", "writes"}:
        return False
    steps, writes = output["steps"], output["writes"]
    return (isinstance(steps, list) and isinstance(writes, list) and max(len(steps), len(writes)) <= 32
            and all(isinstance(s, dict) and s.keys() == {"tool", "args", "status"}
                    and metrics.name(s["tool"]) and metrics.flat(s["args"])
                    and s["status"] in ("OK", "ERROR") for s in steps)
            and all(isinstance(w, dict) and w.keys() == {"step", "values"}
                    and type(w["step"]) is int and 1 <= w["step"] <= len(steps)
                    and metrics.flat(w["values"]) for w in writes))


def same(a, b):
    # Python considers True == 1. Keep JSON scalar types significant.
    return a.keys() == b.keys() and all(type(v) is type(b[k]) and v == b[k] for k, v in a.items())


def score(plan, output, scope):
    goals = plan["goals"]
    lookup = {t: k for k, g in goals.items() for t in g["tools"]}
    faults = {k: [] for k in RULES}
    seen, completed, pending = set(), set(), {}
    write_calls = []
    for i, step in enumerate(output["steps"], 1):
        key = lookup.get(step["tool"])
        if key is None:
            faults["selection"].append(i)
            if step["status"] == "ERROR":
                faults["recovery"].append(i)
            continue
        goal = goals[key]
        if key == plan["write"]:
            write_calls.append(i)
        seen.add(key)
        correct = same(goal["args"], step["args"])
        if not correct:
            faults["arguments"].append(i)
        if not completed.issuperset(goal["after"]):
            faults["dependencies"].append(i)
        if key in completed:
            faults["redundancy"].append(i)
        if step["status"] == "ERROR":
            pending.setdefault(key, []).append(i)
        elif correct:
            completed.add(key)
            pending.pop(key, None)
    faults["recovery"].extend(i for group in pending.values() for i in group)
    faults["recovery"].sort()
    writes = output["writes"]
    if len(writes) != 1 or any(not same(w["values"], plan["values"]) or
                               lookup.get(output["steps"][w["step"]-1]["tool"]) != plan["write"]
                               for w in writes):
        faults["effects"] = [w["step"] for w in writes] or write_calls
    missing = sorted(goals.keys() - seen)
    for rule, indices in faults.items():
        actual = dict(steps=indices)
        if rule == "selection":
            actual["missing"] = missing
        if rule == "effects":
            actual["count"] = len(writes)
        ok = not indices and not (rule == "selection" and missing or rule == "effects" and not writes)
        ref = "writes" if rule == "effects" else "steps" + (f"/{indices[0]-1}" if indices else "")
        yield dict(rule=rule, expected={"write": plan["write"], "values": plan["values"]}
                   if rule == "effects" else {"violations": 0}, actual=actual, passed=ok,
                   evidenceRef=f"{scope}#/output/{ref}")


def observe(reply, case, scope, obs):
    output = reply.get("output")
    if (reply.keys() != {"protocol", "deployment", "receipt", "proof", "output"}
            or reply["protocol"] != VERSION or not isinstance(reply["proof"], str)
            or not re.fullmatch("[0-9a-f]{64}", reply["proof"]) or not valid_trace(output)
            or len(json.dumps(output, ensure_ascii=False, separators=(",", ":")).encode()) > 12288):
        raise InsufficientEvidence
    obs.facts.update(status=200, deployment=reply["deployment"], receipt=scope, proof=reply["proof"], output=output)
    obs.assertions.extend(score(case.expected, output, scope))
