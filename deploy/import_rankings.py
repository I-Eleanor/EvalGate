"""Convert paired eval_retrieval JSON into public, pseudonymized rag-v1 rows."""
import argparse
import hashlib
import json
from pathlib import Path


def unique(items):
    obj = dict(items)
    if len(obj) != len(items):
        raise ValueError("duplicate JSON key")
    return obj


def convert(raw, k=None):
    left, right = json.loads(raw.decode("utf-8-sig"), object_pairs_hook=unique)
    depth = left["top_k"]
    k = depth if k is None else k
    if (type(k) is not int or type(depth) is not int or type(right["top_k"]) is not int
            or not 1 <= k <= depth <= 32 or right["top_k"] != depth):
        raise ValueError("incompatible depth")
    rows = []
    digest = hashlib.sha256(raw).hexdigest()
    source = "archive-" + "-".join(digest[i:i+4] for i in range(0, 64, 4))
    seen = set()
    aliases = {}

    def ids(names):
        if not isinstance(names, list) or any(not isinstance(n, str) or not n.strip() for n in names):
            raise ValueError("invalid document")
        return [aliases.setdefault(n, f"d{len(aliases)+1}") for n in names]

    for a, b in zip(left["details"], right["details"], strict=True):
        if (not a["id"] or a["id"] in seen or a["id"] != b["id"] or a["question"] != b["question"]
                or a["expected_sources"] != b["expected_sources"]):
            raise ValueError("unpaired query or different judgments")
        seen.add(a["id"])
        gold = ids(a["expected_sources"])
        x = dict(source=source, depth=depth, left=ids(a["retrieved_sources"]), right=ids(b["retrieved_sources"]))
        if max(len(x["left"]), len(x["right"])) > depth or len(set(gold)) != len(gold) or len(gold) > 32:
            raise ValueError("invalid labels or depth")
        rows.append(dict(caseKey=f"query-{len(rows)+1}", severity="NORMAL", input=x,
                         expected=dict(k=k, relevant=gold)))
    if not 1 <= len(rows) <= 500 or any(r["num_queries"] != len(rows) for r in (left,right)):
        raise ValueError("incomplete archive")
    return rows


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("archive", type=Path)
    parser.add_argument("--k", type=int)
    args = parser.parse_args()
    for row in convert(args.archive.read_bytes(), args.k):
        print(json.dumps(row, separators=(",", ":")))
