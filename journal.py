# -*- coding: utf-8 -*-
"""journal —— 运行日志与自述

两件事，一体两面：

    日志   只增不改不删，一行一事件，TSV
    自述   不是另存一份摘要，而是每次从日志重算出来的

「自述从日志重算」和「事实库可从记忆库重算」是同一条原则：
唯一的事实来源只有日志，摘要永远是可以再算一遍的派生物。

引擎本身不写日志 —— 内核保持纯粹，只负责把 stats 交出来。
写日志是外层的事。

用法：
    import journal
    journal.log_start(J, "0.1", len(E.rules), n_facts, E.max_depth)
    journal.log_query(J, "上级(昆山市, ?X)", result)
    print(journal.autobiography(J))
"""

import os
from datetime import datetime

TYPES = ("START", "QUERY", "WRITE")


# ---------------- 写 ----------------
def _append(path, kind, fields):
    if kind not in TYPES:
        raise ValueError("未知事件类型: %r" % kind)
    clean = [str(f).replace("\t", " ").replace("\n", " ") for f in fields]
    line = "\t".join([datetime.now().strftime("%Y-%m-%dT%H:%M:%S"), kind] + clean)
    with open(path, "a", encoding="utf-8", newline="") as f:
        f.write(line + "\n")


def log_start(path, ver, n_rules, n_facts, depth):
    _append(path, "START", ["ver=%s" % ver, "rules=%d" % n_rules,
                            "facts=%d" % n_facts, "depth=%d" % depth])


def log_query(path, expr, result):
    st = result.get("stats", {})
    _append(path, "QUERY", [expr, result.get("status", "?"),
                            len(result.get("solutions", [])),
                            "nodes=%d" % st.get("nodes", -1),
                            "tries=%d" % st.get("tries", -1)])


def log_write(path, target, delta, note):
    _append(path, "WRITE", [target, "%+d" % delta, note])


# ---------------- 读 ----------------
def read(path):
    if not os.path.exists(path):
        return []
    out = []
    with open(path, encoding="utf-8") as f:
        for line in f:
            parts = line.rstrip("\n").split("\t")
            if len(parts) < 2:
                continue
            out.append({"ts": parts[0], "kind": parts[1], "fields": parts[2:]})
    return out


def _kv(fields):
    d = {}
    for f in fields:
        if "=" in f:
            k, v = f.split("=", 1)
            d[k] = v
    return d


def _int(v, default=0):
    try:
        return int(v)
    except (TypeError, ValueError):
        return default


# ---------------- 自述 ----------------
def autobiography(path, name="我"):
    ev = read(path)
    if not ev:
        return "%s还没运行过。日志是空的，所以关于自己，无话可说。" % name

    starts = [e for e in ev if e["kind"] == "START"]
    queries = [e for e in ev if e["kind"] == "QUERY"]
    writes = [e for e in ev if e["kind"] == "WRITE"]
    last = _kv(starts[-1]["fields"]) if starts else {}

    L = ["我是一段程序。"]

    if last:
        L.append("版本 %s，规则 %s 条，事实 %s 条，深度上限 %s。"
                 % (last.get("ver", "?"), last.get("rules", "?"),
                    last.get("facts", "?"), last.get("depth", "?")))

    L.append("第一次运行 %s，最近一次 %s，一共启动 %d 次。"
             % (ev[0]["ts"], ev[-1]["ts"], len(starts)))

    if queries:
        n = len(queries)
        unk = sum(1 for q in queries if q["fields"][1] == "UNKNOWN")
        L.append("累计回答 %d 个问题，其中 %d 个我答不出，占 %.1f%%。"
                 % (n, unk, 100.0 * unk / n))

        priced = [(q, _int(_kv(q["fields"][3:]).get("nodes"))) for q in queries]
        best, bn = max(priced, key=lambda x: x[1])
        L.append("代价最高的一个：「%s」，用了 %d 个节点。" % (best["fields"][0], bn))

        by_expr = {}
        for q, nodes in priced:
            e = q["fields"][0]
            c, s = by_expr.get(e, (0, 0))
            by_expr[e] = (c + 1, s + nodes)
        hot = sorted(by_expr.items(), key=lambda kv: -kv[1][0])[:3]
        if hot:
            L.append("问得最多的：" + "、".join("「%s」%d 次" % (k, v[0]) for k, v in hot) + "。")
    else:
        L.append("还没有回答过任何问题。")

    if writes:
        w = writes[-1]
        L.append("我改过 %d 次数据，最后一次 %s：%s %s（%s）。"
                 % (len(writes), w["ts"], w["fields"][0],
                    w["fields"][1], w["fields"][2] if len(w["fields"]) > 2 else ""))
    else:
        L.append("我还没改过任何数据。")

    if len(starts) >= 2:
        L.append("我被打断过 %d 次，每次都重新读到同一份日志，所以我知道上一个我是谁。"
                 % (len(starts) - 1))
    else:
        L.append("我只活过一次，还没有被打断过。")

    return "\n".join(L)


if __name__ == "__main__":
    import sys
    p = sys.argv[1] if len(sys.argv) > 1 else "journal.tsv"
    print(autobiography(p))
    print()
    print("日志行数：%d" % len(read(p)))