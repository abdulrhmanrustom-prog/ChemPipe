"""Global ordering over the disk-backed spool, shared across all input batches."""

from collections import Counter
import json
from .config import canonical


def rank(results, rules):
    selected = [name for name, rule in rules.items() if rule["mode"] == "rank"]
    return sum(results[k] == "pass" for k in selected), len(selected)


def select(db, cap, notify, reject):
    # Binary SQLite text collation follows Unicode code point order for UTF-8.
    query = """SELECT i,core,result FROM rows WHERE core!=''
             ORDER BY core,score DESC,identity,id,source,i"""
    before = Counter()
    after = Counter()
    acyclic = db.execute("SELECT COUNT(*) FROM rows WHERE core=''").fetchone()[0]
    current = None
    size = 0
    for n, (i, core, record) in enumerate(db.execute(query), 1):
        notify("Scaffold selection", n)
        if core != current:
            if size:
                before[size] += 1
            current, size = core, 0
        size += 1
        if cap and size > cap:
            result = json.loads(record)
            reject(result, "selection", "Non-empty scaffold cap")
            db.execute("UPDATE rows SET result=? WHERE i=?", (canonical(result), i))
    if size:
        before[size] += 1
    for size, count in before.items():
        after[min(size, cap) if cap else size] += count
    return acyclic, dict(before), dict(after)
