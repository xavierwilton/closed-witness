# -*- coding: utf-8 -*-
"""bundle —— 实体包：按一个名字，把它身上挂的知识一次拉出来

人类记忆按「包」组织：提到一个东西，回来的是关于它的一整束，不是一条关系。
本文件提供这个视图。它不改引擎，只换一个查询入口——按实体查，不按谓词查。

关键约束：包里必须把「直接记的」和「推出来的」分开显示。
人回忆时这两样混在一起，混了就会把推断当成记忆。这里不许混。

跑法：
    py -3.12 kb/admit.py     （先生成 facts.tsv 与 evidence_index.tsv）
    py -3.12 bundle.py 昆山市 上海市
"""

import os
import sys

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

import engine  # noqa: E402

FACTS = os.path.join(HERE, "facts.tsv")
RULES = os.path.join(HERE, "rules.pl")
INDEX = os.path.join(HERE, "evidence_index.tsv")


def load_index(path):
    """evidence_index.tsv -> [(谓词, 参数元组, 来源ID, 等级)]"""
    rows = []
    if not os.path.exists(path):
        return rows
    with open(path, encoding="utf-8") as f:
        for line in f:
            line = line.rstrip("\n")
            if not line.strip() or line.startswith("#"):
                continue
            p = line.split("\t")
            if len(p) < 3:
                continue
            rows.append((p[0], tuple(p[1:-2]), p[-2], p[-1]))
    return rows


def derived_signatures(E):
    """规则产出、事实库里没有的谓词 -> 只能靠推，没有来源"""
    fact_preds = {pred for (pred, _arity) in E.facts}
    sig = set()
    for head, _body in E.rules:
        pred = head[0]
        if pred not in fact_preds:
            sig.add((pred, len(head[1])))
    return sig


def bundle(name, E, index):
    print("实体包：%s" % name)
    print()

    direct = [r for r in index if name in r[1]]
    fact_pairs = {r[1] for r in direct}
    print("  ── 直接记录（有来源，可追）")
    if not direct:
        print("     （空）这个名字在事实库里没有任何一条边")
    for pred, args, sid, level in direct:
        print("     [FACT %s] %s(%s)" % (level, pred, ", ".join(args)))
        print("               source = %s" % sid)
    print()

    print("  ── 可推导（无来源，靠规则，错了要查规则）")
    seen = set()
    hit = False
    for pred, arity in sorted(derived_signatures(E)):
        for pos in range(arity):
            args = ["?V%d" % i for i in range(arity)]
            args[pos] = name
            r = E.query(pred, *args, limit=16)
            if r["status"] != "FOUND":
                continue
            for sol in r["solutions"]:
                shown = []
                for a in args:
                    shown.append(name if a == name else sol.get(a.lstrip("?"), a))
                line = "%s(%s)" % (pred, ", ".join(shown))
                if line in seen:
                    continue
                seen.add(line)
                hit = True
                print("     [DERIVED] %s" % line)
    if not hit:
        print("     （空）没有任何规则能从它推出东西")
    print()


def main():
    E = engine.build(FACTS, RULES)
    index = load_index(INDEX)
    names = sys.argv[1:] or ["昆山市", "上海市"]
    for n in names:
        bundle(n, E, index)


if __name__ == "__main__":
    main()