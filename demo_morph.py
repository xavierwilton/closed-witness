# -*- coding: utf-8 -*-
"""demo_morph —— 形态学 V0

四组测试 + 一条零知识基线，回答三个问题：
    1. 规则能覆盖多少常规词
    2. 没人教过的虚构词（Wug test）能不能按规则造出来
    3. 没有规则的时候，它会不会瞎猜
"""

import os
import sys
import tempfile

import engine
import morph

try:
    sys.stdout.reconfigure(encoding="utf-8")
except Exception:
    pass

# V0 快照：不装例外表，只有规则。L-014 的数字必须能原样复现。
E = morph.build(irregular_path=None)
ROWS = morph.load_words()

# 零知识基线：只装「拼」，一条复数规则都没有
_fd, _probe = tempfile.mkstemp(suffix=".pl")
os.close(_fd)
with open(_probe, "w", encoding="utf-8") as f:
    f.write("拼(空, ?Y, ?Y).\n拼(序(?H, ?T), ?Y, 序(?H, ?R)) :- 拼(?T, ?Y, ?R).\n")
E0 = engine.Engine({}, engine.load_rules(_probe))
os.remove(_probe)


def run(rows):
    out = []
    for word, gold, g in rows:
        # D 组问的是「过去式」。引擎里没有这个谓词，就该拒答。
        pred = "过去式" if g == "D" else "复数"
        res, status, nodes, nsol = morph.ask(E, pred, word)
        out.append({"word": word, "gold": gold, "got": res,
                    "status": status, "nodes": nodes, "nsol": nsol, "group": g})
    return out


REC = run(ROWS)

TITLES = {
    "A": "A 规则覆盖的常规词（末字 s/x/z/ch/sh、辅音+y、一般词）",
    "B": "B 不规则词（规则必然造错，人类孩子也这样）",
    "C": "C Wug test：从没见过的虚构词",
    "D": "D 无规则的过去式（引擎里一条过去式规则都没写）",
}
VERDICT = {"A": "应生成正确", "B": "预期造错或拒答", "C": "应生成正确", "D": "应拒答"}


def judge(r):
    """返回 ok / wrong / unknown"""
    if r["group"] == "D":
        return "ok" if r["status"] == "UNKNOWN" else "wrong"
    if r["status"] == "UNKNOWN":
        return "unknown"
    return "ok" if r["got"] == r["gold"] else "wrong"


for g in ("A", "B", "C", "D"):
    rows = [r for r in REC if r["group"] == g]
    tally = {"ok": 0, "wrong": 0, "unknown": 0}
    for r in rows:
        r["verdict"] = judge(r)
        tally[r["verdict"]] += 1

    print("【%s】%d 个  —— %s" % (TITLES[g], len(rows), VERDICT[g]))
    for r in rows:
        mark = {"ok": "✓", "wrong": "✗", "unknown": "·"}[r["verdict"]]
        shown = r["got"] if r["got"] is not None else "UNKNOWN"
        extra = "" if r["got"] == r["gold"] else "   (应为 %s)" % r["gold"]
        print("  %s %-9s -> %-12s%s" % (mark, r["word"], shown, extra))
    nodes = [r["nodes"] for r in rows]
    multi = sum(1 for r in rows if r["nsol"] > 1)
    print("  小计：对 %d / 错 %d / 拒答 %d   平均 nodes %.1f   多解 %d 个（唯一解 %d）"
          % (tally["ok"], tally["wrong"], tally["unknown"],
             sum(nodes) / len(nodes) if nodes else 0, multi, len(rows) - multi))
    print()

print("=" * 68)
print("零知识基线：同样 35 个常规词，只装「拼」、不装任何复数规则")

base = []
for word, gold, g in ROWS:
    if g != "A":
        continue
    res, status, nodes, nsol = morph.plural(E0, word)
    base.append((word, res))
n_ans = sum(1 for _w, res in base if res is not None)
print("  答出来 %d 个 / %d 个，拒答 %d 个" % (n_ans, len(base), len(base) - n_ans))
print("  答出来的内容：%s" % (sorted({r for _w, r in base if r is not None})[:5] or "无"))

print()
print("=" * 68)
nA = [r for r in REC if r["group"] == "A"]
nC = [r for r in REC if r["group"] == "C"]
okA = sum(1 for r in nA if r["verdict"] == "ok")
okC = sum(1 for r in nC if r["verdict"] == "ok")
print("常规词正确率 %d/%d = %.1f%%" % (okA, len(nA), 100.0 * okA / len(nA)))
print("虚构词正确率 %d/%d = %.1f%%  —— 这些词从未出现在任何词表里"
      % (okC, len(nC), 100.0 * okC / len(nC)))